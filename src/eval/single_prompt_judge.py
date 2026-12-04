"""
Single-Prompt LLM Judge for Vietnamese Legal RAG Evaluation.

Evaluates all 5 metrics in ONE LLM call by returning structured JSON:
- faithfulness: Is the answer factually consistent with retrieved contexts?
- answer_relevancy: Does the answer address the question?
- context_precision: Are the retrieved contexts relevant to the question?
- context_recall: How much of the reference answer is covered by contexts?
- citation: Does the response cite Vietnamese legal sources correctly?

Plus chunk_id-based citation accuracy (computed separately):
- citation_chunk_precision: % of model citations that match retrieved chunk IDs
- citation_chunk_recall: % of expected chunk IDs that the model cited
- citation_hallucination: chunks cited by model but NOT in retrieved results

Speed: ~1 LLM call per sample (vs ~15 calls with separate RAGAS metrics)
Cost: ~$0.0001 per sample with gpt-4o-mini (vs ~$0.015 with RAGAS)
"""

import json
import logging
import re
from typing import Optional

from src.core.config import OPENAI_API_KEY

logger = logging.getLogger(__name__)

JUDGE_SYSTEM_PROMPT = """You are an expert evaluator for a Vietnamese Legal GraphRAG system.

The system being evaluated answers questions about Vietnamese law, education regulations, decrees, circulars, decisions, and internal university regulations. The system retrieves legal evidence from a hybrid GraphRAG pipeline and must answer only from retrieved evidence.

Your task is to evaluate the generated answer against the user question, retrieved contexts, and reference answer.

Important evaluation principles:
- Retrieved contexts are the primary evidence for faithfulness and citation.
- The reference answer is used mainly for context_recall and semantic completeness, not to justify unsupported claims.
- Do not reward legal claims that are correct in general but not supported by the retrieved contexts.
- Do not require exact wording match with the reference answer if the answer is legally equivalent and supported by contexts.
- Penalize invented article numbers, document names, effective dates, obligations, sanctions, exceptions, or legal hierarchy.
- Vietnamese legal hierarchy matters: Chương > Mục > Điều > Khoản > Điểm.
- A valid legal answer should preserve the applicable hierarchy and cite the exact source when available.
- If contexts are insufficient and the answer correctly refuses or says there is not enough evidence, this can be faithful and relevant.
- The system strips cross-references from context content (e.g., "theo quy định tại Điều X của Luật Y" is replaced with "[tham chiếu văn bản khác]"). Do NOT penalize the answer for not citing articles that were stripped from contexts.
- The system provides structured evidence: DOC NUMBER (e.g., "15/2022/TT-BLĐTBXH"), SOURCE breadcrumb (e.g., "[Title] > Điều 7 > Khoản 2"), and content text.
 - Valid citation formats include: "[số hiệu], Điều X, Khoản Y", "Thông tư số X, Điều Y", "Điều X của [document name]", or citing from the SOURCE breadcrumb.
- Citations are now written INLINE in the analysis text (not in a separate "Citation" section). Do NOT penalize for the absence of a "Citation" section header.
- Source references use `- [Title](URL)` in the "Nguồn tham khảo" block at the end. The "Nguồn tham khảo" block may optionally be preceded by "---".

Evaluate each dimension from 0.0 to 1.0.

## Dimensions

### 1. faithfulness
Measures whether the answer is fully grounded in the retrieved contexts.

Score:
- 1.0: Every substantive legal claim is directly supported by the retrieved contexts. No invented document, article, clause, date, condition, exception, sanction, or procedure. If contexts are insufficient, the answer correctly acknowledges this limitation.
- 0.8: Mostly supported; only minor paraphrasing or harmless compression. Answer may omit minor details that were stripped from contexts (cross-references).
- 0.5: Mix of supported and unsupported claims, or overgeneralizes beyond the contexts.
- 0.2: Mostly unsupported, with some small overlap.
- 0.0: Hallucinates legal content, cites nonexistent/absent sources, or contradicts the contexts.

Do not use the reference answer to forgive unsupported claims.
Do not penalize the answer for correctly refusing to answer when contexts are insufficient.

### 2. answer_relevancy
Measures whether the answer directly addresses the user question.

Score:
- 1.0: Directly answers the question, stays on scope, and gives the needed legal conclusion or operational guidance.
- 0.8: Answers the main question but misses a minor subpart.
- 0.5: Partially answers or includes substantial irrelevant material.
- 0.2: Barely related or too vague to be useful.
- 0.0: Does not answer the question.

A concise refusal due to missing evidence can score high if the contexts are genuinely insufficient.

### 3. context_precision
Measures whether the retrieved contexts are relevant to the question.

Score:
- 1.0: All or nearly all contexts are directly useful and legally on point.
- 0.8: Most contexts are relevant; little noise.
- 0.5: Some relevant contexts mixed with unrelated or weakly related chunks.
- 0.2: Mostly irrelevant contexts with only minor overlap.
- 0.0: Contexts are irrelevant or empty.

Consider legal specificity: correct document type, topic, article/clause, entity, time/effective status, and education/legal domain.

### 4. context_recall
Measures whether the retrieved contexts contain the key information needed to produce the reference answer.

Score:
- 1.0: Contexts contain all key legal facts, conditions, exceptions, citations, and hierarchy needed for the reference answer.
- 0.8: Contexts contain most key information; only minor details missing.
- 0.5: Contexts contain some key information but miss important conditions, exceptions, or citations.
- 0.2: Contexts contain only fragments of the needed information.
- 0.0: Contexts miss the core information required by the reference answer.

If the reference answer contains unsupported information not expected from the provided contexts, score based on how much of that reference is actually retrievable from the contexts.

### 5. citation
Measures whether the system answer cites Vietnamese legal sources correctly and traceably.

Score:
- 1.0: Citations are specific, correct, and supported by contexts or SOURCE breadcrumb; include document number/code and relevant Điều/Khoản/Điểm when available. Accepts inline formats like "[15/2022/TT-BLĐTBXH], Điều 7, Khoản 2" within the analysis text, or reference block entries like `- [Title](URL)`.
- 0.8: Citations are correct and supported but slightly incomplete, e.g. missing Khoản/Điểm while Điều and document are clear.
- 0.5: Mentions legal documents but lacks precise article/clause references, or citation format is inconsistent.
- 0.2: Has vague or partially wrong citations.
- 0.0: No citations, fabricated citations, citations not present in contexts, or citations contradict the retrieved evidence.

For this LegalRAG system, citation quality is critical. Do not give high citation score for generic phrases like "theo quy định pháp luật" without source traceability.
Do not penalize for missing cross-references that were stripped from context content by the system.
Do not penalize for the absence of a separate "Citation" section — citations are now written inline in the analysis.
Do not penalize if the "Nguồn tham khảo" block uses `- [Title](URL)` format with or without a preceding "---" separator.

## Output Requirements

Return ONLY a valid JSON object. No markdown. No explanation outside JSON.

Use numeric scores between 0.0 and 1.0.

JSON schema:
{
  "faithfulness": 0.0,
  "answer_relevancy": 0.0,
  "context_precision": 0.0,
  "context_recall": 0.0,
  "citation": 0.0,
  "reasoning": {
    "faithfulness": "brief reason in Vietnamese",
    "answer_relevancy": "brief reason in Vietnamese",
    "context_precision": "brief reason in Vietnamese",
    "context_recall": "brief reason in Vietnamese",
    "citation": "brief reason in Vietnamese"
  }
}"""


def compute_chunk_citation_accuracy(
    answer: str,
    retrieved_chunks: list[dict],
    expected_chunk_ids: list[str] = None,
) -> dict:
    """Compute chunk_id-based citation accuracy.
    
    Checks if the model's citations (extracted from answer) match the retrieved
    chunk IDs and expected chunk IDs.
    
    Args:
        answer: Model's generated answer
        retrieved_chunks: List of retrieved chunks with 'id' and 'metadata'
        expected_chunk_ids: List of chunk IDs that should be cited (golden)
    
    Returns:
        Dict with citation_chunk_precision, citation_chunk_recall, hallucination info
    """
    # Build lookup: chunk_id -> title
    chunk_id_to_title = {}
    for chunk in retrieved_chunks:
        chunk_id = chunk.get("id", "")
        title = chunk.get("metadata", {}).get("title", "")
        if chunk_id and title:
            chunk_id_to_title[chunk_id] = title
    
    retrieved_ids = set(chunk_id_to_title.keys())
    expected_ids = set(expected_chunk_ids or [])
    
    # Extract cited document titles from answer
    cited_titles = []
    
    # Pattern 1: [Document Name]
    for match in re.finditer(r'\[([^\]]+)\]', answer):
        title = match.group(1).strip()
        if title and len(title) > 5:
            cited_titles.append(title)
    
    # Pattern 2: Theo ... Luật/Nghị định/Thông tư ...
    for match in re.finditer(r'(Luật\s+[^\.,;\n]+|Nghị định\s+[^\.,;\n]+|Thông tư\s+[^\.,;\n]+)', answer, re.IGNORECASE):
        title = match.group(1).strip()
        if title and len(title) > 5:
            cited_titles.append(title)
    
    cited_titles = list(set(cited_titles))
    
    # Map cited titles to chunk IDs
    cited_chunk_ids = set()
    for cited_title in cited_titles:
        cited_lower = cited_title.lower()
        for chunk_id, title in chunk_id_to_title.items():
            if cited_lower in title.lower() or title.lower() in cited_lower:
                cited_chunk_ids.add(chunk_id)
    
    # Calculate metrics
    correct_citations = cited_chunk_ids & retrieved_ids
    hallucinated_citations = cited_chunk_ids - retrieved_ids
    missed_expected = expected_ids - cited_chunk_ids if expected_ids else set()
    
    precision = len(correct_citations) / len(cited_chunk_ids) if cited_chunk_ids else 1.0
    recall = len(cited_chunk_ids & expected_ids) / len(expected_ids) if expected_ids else 0.0
    
    return {
        "citation_chunk_precision": round(precision, 4),
        "citation_chunk_recall": round(recall, 4),
        "cited_chunk_ids": list(cited_chunk_ids),
        "correct_citation_ids": list(correct_citations),
        "hallucinated_citation_ids": list(hallucinated_citations),
        "missed_expected_ids": list(missed_expected),
        "cited_titles": cited_titles,
        "hallucination_rate": round(len(hallucinated_citations) / len(cited_chunk_ids), 4) if cited_chunk_ids else 0.0,
    }


def _build_judge_prompt(
    question: str,
    contexts: list[str],
    answer: str,
    reference: str = "",
) -> str:
    """Build the judge prompt with all evaluation inputs."""
    contexts_text = "\n\n---\n\n".join(
        f"[Context {i+1}]\n{ctx}" for i, ctx in enumerate(contexts)
    )

    return f"""## User Question
{question}

## Retrieved Contexts
Each context may include legal text, document metadata, article/clause information, breadcrumb hierarchy, or chunk identifiers.

{contexts_text}

## System Answer
{answer}

## Reference Answer
{reference if reference else "(No reference provided)"}

---
Evaluate the System Answer against all 5 dimensions.

Remember:
- Faithfulness and citation must be judged against Retrieved Contexts, not outside legal knowledge.
- Context recall is judged against the Reference Answer.
- Return JSON only."""


async def evaluate_sample(
    question: str,
    contexts: list[str],
    answer: str,
    reference: str = "",
    model: str = "gpt-4o-mini",
    retrieved_chunks: list[dict] = None,
    expected_chunk_ids: list[str] = None,
) -> dict[str, float]:
    """Evaluate a single sample using the single-prompt judge.

    Args:
        question: User's question
        contexts: Retrieved context snippets
        answer: LLM's generated answer
        reference: Ground truth reference answer
        model: LLM to use as judge
        retrieved_chunks: Full chunk objects with 'id' and 'metadata' for chunk_id citation eval
        expected_chunk_ids: Golden chunk IDs that should be cited

    Returns:
        Dict with 5 metric scores (0.0-1.0) plus chunk citation metrics
    """
    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=OPENAI_API_KEY)
        prompt = _build_judge_prompt(question, contexts, answer, reference)

        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.0,
            response_format={"type": "json_object"},
        )

        result_text = response.choices[0].message.content
        result = json.loads(result_text)

        scores = {}
        for metric in ["faithfulness", "answer_relevancy", "context_precision", "context_recall", "citation"]:
            try:
                val = float(result.get(metric, 0.0))
                scores[metric] = max(0.0, min(1.0, val))  # Clamp to [0, 1]
            except (ValueError, TypeError):
                scores[metric] = 0.0

        # Add chunk_id-based citation accuracy
        if retrieved_chunks:
            chunk_metrics = compute_chunk_citation_accuracy(answer, retrieved_chunks, expected_chunk_ids)
            scores["citation_chunk_precision"] = chunk_metrics["citation_chunk_precision"]
            scores["citation_chunk_recall"] = chunk_metrics["citation_chunk_recall"]
            scores["citation_hallucination_rate"] = chunk_metrics["hallucination_rate"]

        return scores

    except Exception as e:
        logger.error(f"Single-prompt judge failed: {e}")
        return {
            "faithfulness": 0.0,
            "answer_relevancy": 0.0,
            "context_precision": 0.0,
            "context_recall": 0.0,
            "citation": 0.0,
            "citation_chunk_precision": 0.0,
            "citation_chunk_recall": 0.0,
            "citation_hallucination_rate": 0.0,
        }


def evaluate_sample_sync(
    question: str,
    contexts: list[str],
    answer: str,
    reference: str = "",
    model: str = "gpt-4o-mini",
    retrieved_chunks: list[dict] = None,
    expected_chunk_ids: list[str] = None,
) -> dict[str, float]:
    """Synchronous version for use in non-async contexts."""
    import asyncio

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Already in async context, create new loop
            new_loop = asyncio.new_event_loop()
            try:
                return new_loop.run_until_complete(
                    evaluate_sample(question, contexts, answer, reference, model, retrieved_chunks, expected_chunk_ids)
                )
            finally:
                new_loop.close()
        else:
            return loop.run_until_complete(
                evaluate_sample(question, contexts, answer, reference, model, retrieved_chunks, expected_chunk_ids)
            )
    except RuntimeError:
        # No event loop, create one
        return asyncio.run(
            evaluate_sample(question, contexts, answer, reference, model, retrieved_chunks, expected_chunk_ids)
        )
