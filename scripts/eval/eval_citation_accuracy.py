"""
Citation Accuracy Evaluation

Evaluates whether LLM responses cite chunks that were actually retrieved.
Uses the relative_chunks stored in test cases as ground truth.

Metrics:
- citation_recall: % of retrieved chunks that the model correctly cited
- citation_precision: % of model citations that match retrieved chunks
- citation_hallucination: chunks cited by model but NOT in retrieved results

Usage:
    uv run python eval/scripts/eval_citation_accuracy.py
"""

import asyncio
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.core.config import LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, OPENAI_API_KEY

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

TEST_CASES_PATH = Path(__file__).parent.parent / "cases" / "education_graphrag_coverage_50.json"
OUTPUT_PATH = Path(__file__).parent.parent / "results" / "citation_accuracy_report.json"


def extract_citations_from_response(response: str) -> list[str]:
    """Extract document titles/chunk IDs cited in the response.
    
    Looks for patterns like:
    - [Document Name]
    - Theo Điều X [Document Name]
    - Nguồn: Document Name
    """
    citations = []
    
    # Pattern 1: [Document Name]
    bracket_pattern = r'\[([^\]]+)\]'
    for match in re.finditer(bracket_pattern, response):
        title = match.group(1).strip()
        if title and len(title) > 5:
            citations.append(title)
    
    # Pattern 2: Theo ... Luật/Nghị định/Thông tư ...
    law_pattern = r'(Luật\s+[^\.,;\n]+|Nghị định\s+[^\.,;\n]+|Thông tư\s+[^\.,;\n]+)'
    for match in re.finditer(law_pattern, response, re.IGNORECASE):
        title = match.group(1).strip()
        if title and len(title) > 5:
            citations.append(title)
    
    return list(set(citations))


def check_citation_accuracy(
    model_citations: list[str],
    retrieved_chunks: list[dict],
) -> dict[str, Any]:
    """Check if model citations match retrieved chunks."""
    retrieved_titles = set()
    retrieved_chunk_ids = set()
    
    for chunk in retrieved_chunks:
        title = chunk.get("metadata", {}).get("title", "")
        chunk_id = chunk.get("id", "")
        if title:
            retrieved_titles.add(title.lower())
        if chunk_id:
            retrieved_chunk_ids.add(chunk_id)
    
    # Check each model citation
    correct_citations = []
    hallucinated_citations = []
    
    for citation in model_citations:
        citation_lower = citation.lower()
        
        # Check if citation matches any retrieved chunk title
        is_match = False
        for retrieved_title in retrieved_titles:
            if citation_lower in retrieved_title or retrieved_title in citation_lower:
                is_match = True
                break
        
        if is_match:
            correct_citations.append(citation)
        else:
            hallucinated_citations.append(citation)
    
    # Calculate metrics
    total_citations = len(model_citations)
    correct_count = len(correct_citations)
    hallucinated_count = len(hallucinated_citations)
    
    precision = correct_count / total_citations if total_citations > 0 else 0.0
    recall = correct_count / len(retrieved_chunks) if retrieved_chunks else 0.0
    
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "total_citations": total_citations,
        "correct_citations": correct_citations,
        "hallucinated_citations": hallucinated_citations,
        "hallucination_rate": round(hallucinated_count / total_citations, 4) if total_citations > 0 else 0.0,
    }


async def generate_answer(query: str, context_chunks: list[dict]) -> str:
    """Generate answer using OpenAI GPT-4o-mini."""
    import openai
    
    client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY)
    
    # Build context from chunks
    context = "\n\n".join([
        f"[{chunk.get('metadata', {}).get('title', 'Unknown')}] {chunk.get('content', '')}"
        for chunk in context_chunks[:5]
    ])
    
    system_prompt = """Bạn là trợ lý pháp lý. Trả lời câu hỏi dựa trên ngữ cảnh được cung cấp.
Khi trích dẫn, phải ghi rõ tên văn bản trong ngoặc vuông [Tên văn bản].
Nếu không tìm thấy thông tin, nói rõ "không có căn cứ"."""
    
    user_prompt = f"""Ngữ cảnh:
{context}

Câu hỏi: {query}

Trả lời (có trích dẫn):"""
    
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
        max_tokens=1000,
    )
    
    return response.choices[0].message.content


async def main():
    """Run citation accuracy evaluation."""
    # Load test cases
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        test_cases = json.load(f)
    
    # Filter cases with relative_chunks
    valid_cases = [tc for tc in test_cases if tc.get("relative_chunks")]
    logger.info(f"Loaded {len(valid_cases)} test cases with relative_chunks")
    
    results = []
    total_precision = 0.0
    total_recall = 0.0
    total_hallucinations = 0
    
    for i, tc in enumerate(valid_cases):
        tc_id = tc.get("id", f"EDU-GR-{i+1:03d}")
        query = tc.get("query", "")
        chunks = tc.get("relative_chunks", [])
        
        logger.info(f"[{i+1}/{len(valid_cases)}] Evaluating {tc_id}: {query[:60]}...")
        
        try:
            # Generate answer
            response = await generate_answer(query, chunks)
            
            # Extract citations
            model_citations = extract_citations_from_response(response)
            
            # Check accuracy
            accuracy = check_citation_accuracy(model_citations, chunks)
            
            result = {
                "id": tc_id,
                "query": query,
                "response": response[:500],
                "model_citations": model_citations,
                "citation_accuracy": accuracy,
            }
            
            results.append(result)
            total_precision += accuracy["precision"]
            total_recall += accuracy["recall"]
            total_hallucinations += accuracy["hallucinated_citations"].__len__()
            
            logger.info(f"  Citations: {model_citations}")
            logger.info(f"  Precision: {accuracy['precision']:.2f}, Recall: {accuracy['recall']:.2f}, Hallucinations: {len(accuracy['hallucinated_citations'])}")
            
        except Exception as e:
            logger.error(f"  Error: {e}")
            results.append({
                "id": tc_id,
                "query": query,
                "error": str(e),
            })
        
        # Delay
        await asyncio.sleep(7)
    
    # Summary
    n = len([r for r in results if "citation_accuracy" in r])
    summary = {
        "total_cases": len(valid_cases),
        "evaluated_cases": n,
        "avg_precision": round(total_precision / n, 4) if n > 0 else 0,
        "avg_recall": round(total_recall / n, 4) if n > 0 else 0,
        "total_hallucinated_citations": total_hallucinations,
        "details": results,
    }
    
    # Save report
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    
    logger.info(f"\nCitation Accuracy Report:")
    logger.info(f"  Total cases: {summary['total_cases']}")
    logger.info(f"  Evaluated: {summary['evaluated_cases']}")
    logger.info(f"  Avg Precision: {summary['avg_precision']:.2%}")
    logger.info(f"  Avg Recall: {summary['avg_recall']:.2%}")
    logger.info(f"  Total Hallucinated Citations: {summary['total_hallucinated_citations']}")
    logger.info(f"  Report saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
