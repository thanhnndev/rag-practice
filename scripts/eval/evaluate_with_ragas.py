"""
Ragas-based Evaluation Script for RAG Pipeline

Evaluates the LegalAgent RAG flow using the standard Ragas framework.
Measures metrics:
- Faithfulness (is the answer grounded in retrieved context?)
- Answer Relevancy (is the answer directly relevant to the user query?)
- Context Precision (is the retriever fetching highly precise and relevant information?)

Usage:
    uv run python eval/scripts/evaluate_with_ragas.py
"""

import os
import json
import time
import asyncio
import logging
import statistics
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path
import pandas as pd

from dotenv import load_dotenv
load_dotenv()

# Fix imports for running as a script within the project
import sys
project_root = str(Path(__file__).parent.parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)
src_path = str(Path(project_root) / "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

from src.agent.agent import LegalAgent
from src.graphrag.retriever import GraphRAGRetriever
from src.services.route_handler import get_route_handler

# Ragas & Datasets imports
from datasets import Dataset
from openai import AsyncOpenAI
from ragas.llms import llm_factory
from langchain_core.embeddings import Embeddings
from ragas.metrics import faithfulness, answer_relevancy, context_precision
from ragas import evaluate

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("ragas_evaluator")


class RagasLocalEmbeddings(Embeddings):
    """
    Elegant wrapper conforming to LangChain Embeddings protocol,
    reusing the initialized local HuggingFace SentenceTransformer embedder.
    """
    def __init__(self):
        from src.services.embedder import get_embedder
        self.embedder = get_embedder()
        
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self.embedder.embed_batch(texts)
        
    def embed_query(self, text: str) -> List[float]:
        return self.embedder.embed_query(text)


class RagasEvaluator:
    def __init__(self, evaluator_model: str = "gemini-2.5-flash", batch_size: int = 2):
        self.evaluator_model = evaluator_model
        self.eval_batch_size = batch_size
        self.retriever = GraphRAGRetriever()
        self.route_handler = get_route_handler()
        self.agent = LegalAgent(model="gpt-4o-mini")
        
        # Configure output directories
        self.results_dir = Path(project_root) / "eval_results"
        self.results_dir.mkdir(exist_ok=True)
        
        # Initialize Ragas Async Evaluator LLM and Embeddings
        logger.info(f"Initializing Ragas evaluator with model: {evaluator_model}...")
        
        if "gemini" in evaluator_model.lower():
            google_key = os.getenv("GOOGLE_API_KEY")
            if not google_key:
                raise ValueError("GOOGLE_API_KEY is missing in .env")
            from google import genai
            google_client = genai.Client(api_key=google_key)
            self.evaluator_llm = llm_factory(
                evaluator_model,
                provider="google",
                client=google_client
            )
        else:
            async_client = AsyncOpenAI()
            self.evaluator_llm = llm_factory(evaluator_model, client=async_client)
            
        logger.info("Initializing Ragas with local HuggingFace Embeddings (truro7/vn-law-embedding)...")
        self.evaluator_embeddings = RagasLocalEmbeddings()
        
        # Configure the standard metric instances
        faithfulness.llm = self.evaluator_llm
        
        # --- CUSTOM PROMPTS (Approach 2) ---
        # Customize statement generator to ignore conversational noise and pleasantries
        faithfulness.statement_generator_prompt.instruction = """Given a question and an answer, analyze the complexity of each sentence in the answer. 
Break down each sentence into one or more fully understandable statements. Ensure that no pronouns are used in any statement. 

CRITICAL INSTRUCTION: Ignore all conversational fillers, greetings, pleasantries, introductory transitions (e.g., 'Dưới đây là câu trả lời...', 'Theo quy định hiện hành...', 'Chào bạn...'), and closing remarks (e.g., 'Hy vọng thông tin trên hữu ích...'). 
Do NOT extract them as statements. Only extract substantive factual assertions of law, policy, or requirements.

Format the outputs in JSON."""

        # Customize NLI statements check to be lenient with conversational transitions if they slip through
        faithfulness.nli_statements_prompt.instruction = """Your task is to judge the faithfulness of a series of statements based on a given context. 
For each statement you must return verdict as 1 if the statement can be directly inferred based on the context or 0 if the statement can not be directly inferred based on the context.

CRITICAL INSTRUCTION: If any statement is a conversational filler, general transition, or pleasantry that does not contain specific facts, give it a verdict of 1 (faithful). Do not penalize general conversation."""

        answer_relevancy.llm = self.evaluator_llm
        answer_relevancy.embeddings = self.evaluator_embeddings
        context_precision.llm = self.evaluator_llm
        
        self.metrics = [faithfulness, answer_relevancy, context_precision]
        logger.info("Ragas metrics initialized with custom, conversation-friendly prompts.")

    async def evaluate_rag_pipeline(
        self, 
        case_file: Optional[str] = None, 
        max_cases: Optional[int] = None,
        live_query: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Runs RAG pipeline evaluation on designated test cases or a single live query, and evaluates them via Ragas.
        """
        evaluation_data = []
        detailed_results = []
        
        if live_query:
            logger.info(f"🚀 Running Live Query Evaluation for: '{live_query}'")
            start_time = time.time()
            try:
                # 1. Retrieve contexts via GraphRAG
                retrieval_response = await self.retriever.retrieve_hybrid(live_query, limit=5)
                retrieved_contexts = [r["content"] for r in retrieval_response.results]
                
                if not retrieved_contexts:
                    retrieved_contexts = ["Không tìm thấy tài liệu pháp lý liên quan."]
                
                # 2. Generate answer via LegalAgent
                agent_response = self.agent.run(live_query)
                duration = time.time() - start_time
                
                # Synthesize a reference answer from retrieved context using OpenAI
                logger.info("Generating zero-shot gold reference from retrieved contexts...")
                ref_prompt = f"Dựa vào các ngữ cảnh luật sau đây, hãy viết một câu trả lời ngắn gọn, chính xác (1-2 câu) để làm đáp án chuẩn tham chiếu cho câu hỏi '{live_query}':\n" + "\n".join(retrieved_contexts[:2])
                from openai import OpenAI
                openai_client = OpenAI()
                completion = openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": ref_prompt}]
                )
                reference_answer = completion.choices[0].message.content.strip()
                logger.info(f"Generated reference: '{reference_answer}'")
                
                evaluation_data.append({
                    "user_input": live_query,
                    "response": agent_response,
                    "retrieved_contexts": retrieved_contexts,
                    "reference": reference_answer
                })
                
                detailed_results.append({
                    "id": "LIVE-01",
                    "query": live_query,
                    "category": "Live Query",
                    "response": agent_response,
                    "retrieved_contexts": retrieved_contexts,
                    "latency_sec": round(duration, 2),
                    "gold_source": "Live Query Contexts",
                    "expected_keywords": []
                })
            except Exception as e:
                logger.error(f"Failed to process live query: {e}", exc_info=True)
                return {}
        else:
            logger.info(f"🚀 Loading test cases from {case_file}...")
            if not os.path.exists(case_file):
                logger.error(f"Test case file not found: {case_file}")
                return {}

            with open(case_file, 'r', encoding='utf-8') as f:
                all_cases = json.load(f)

            logger.info(f"Loaded {len(all_cases)} total test cases.")
            
            # Focus on RAG-based tasks (categories other than simple FAQ routing or those with empty expected sources)
            rag_cases = []
            fast_path_cases = []
            
            for case in all_cases:
                category = case.get("category", "")
                expected_intent = case.get("expected", {}).get("intent", "")
                
                # Fast-path items like FAQ or Out-Of-Scope do not need RAG evaluation
                if expected_intent in ["FAQ", "OOS"] or "Routing" in category:
                    fast_path_cases.append(case)
                else:
                    rag_cases.append(case)
                    
            if max_cases:
                rag_cases = rag_cases[:max_cases]
                
            logger.info(f"Filtered: {len(rag_cases)} RAG cases, {len(fast_path_cases)} FAQ/OOS fast-path cases.")
            
            logger.info("Executing RAG Pipeline for test cases...")
            for i, case in enumerate(rag_cases):
                case_id = case.get("id", f"RAG-{i+1}")
                query = case["query"]
                expected = case.get("expected", {})
                gold_source = expected.get("source") or "Legal Guideline"
                expected_keywords = expected.get("answer_keywords", [])
                
                logger.info(f"[{case_id}] Query: '{query[:45]}...'")
                start_time = time.time()
                
                try:
                    # 1. Initialize tracer for active tool context gathering
                    LegalAgent._active_contexts = []
                    
                    # 2. Generate answer via LegalAgent (which triggers tools under the hood)
                    agent_response = self.agent.run(query)
                    duration = time.time() - start_time
                    
                    # 3. Harvest retrieved contexts that the agent actually read and used
                    retrieved_contexts = list(set(LegalAgent._active_contexts))
                    LegalAgent._active_contexts = [] # clear for safety
                    
                    # Fallback to static retrieval if agent didn't invoke any tools
                    if not retrieved_contexts:
                        retrieval_response = await self.retriever.retrieve_hybrid(query, limit=5)
                        retrieved_contexts = [r["content"] for r in retrieval_response.results]
                        
                    # Final safety fallback
                    if not retrieved_contexts:
                        retrieved_contexts = ["Không tìm thấy tài liệu pháp lý liên quan."]
                    
                    # Synthesize a reference answer from keywords and source for metrics
                    reference_answer = f"Căn cứ vào {gold_source}. Các nội dung chính cần đạt được: {', '.join(expected_keywords)}."
                    
                    # Log success
                    logger.info(f"[{case_id}] Done in {duration:.2f}s | Contexts fetched: {len(retrieved_contexts)}")
                    
                    # Store data for Ragas
                    evaluation_data.append({
                        "user_input": query,
                        "response": agent_response,
                        "retrieved_contexts": retrieved_contexts,
                        "reference": reference_answer
                    })
                    
                    # Store detailed info for the final report
                    detailed_results.append({
                        "id": case_id,
                        "query": query,
                        "category": case.get("category", "Legal"),
                        "response": agent_response,
                        "retrieved_contexts": retrieved_contexts,
                        "latency_sec": round(duration, 2),
                        "gold_source": gold_source,
                        "expected_keywords": expected_keywords
                    })
                    
                except Exception as e:
                    logger.error(f"[{case_id}] Failed to process: {e}", exc_info=True)
                    detailed_results.append({
                        "id": case_id,
                        "query": query,
                        "error": str(e)
                    })

        # Check if we have gathered RAG evaluation rows
        if not evaluation_data:
            logger.error("No valid evaluation records gathered. Evaluation aborted.")
            return {}

        # 4. Trigger Ragas Evaluation with Sequential Batching & Retries to prevent timeouts & API rate limits
        logger.info("🔥 Starting Ragas Evaluation with Sequential Batching...")
        eval_start = time.time()
        
        batch_size = getattr(self, "eval_batch_size", 2)
        logger.info(f"Using evaluation batch size of {batch_size} cases to prevent timeouts.")
        
        dfs = []
        total_batches = (len(evaluation_data) + batch_size - 1) // batch_size
        
        for batch_idx in range(total_batches):
            start_idx = batch_idx * batch_size
            end_idx = min(start_idx + batch_size, len(evaluation_data))
            batch_data = evaluation_data[start_idx:end_idx]
            
            logger.info(f"Evaluating Batch {batch_idx+1}/{total_batches} (Cases {start_idx+1} to {end_idx})...")
            batch_dataset = Dataset.from_list(batch_data)
            
            max_retries = 3
            backoff = 2
            batch_df = None
            
            for attempt in range(max_retries):
                try:
                    ragas_result = evaluate(
                        dataset=batch_dataset,
                        metrics=self.metrics
                    )
                    batch_df = ragas_result.to_pandas()
                    dfs.append(batch_df)
                    break
                except Exception as e:
                    logger.warning(f"Batch {batch_idx+1} failed on attempt {attempt+1}/{max_retries}: {e}")
                    if attempt < max_retries - 1:
                        sleep_time = backoff ** (attempt + 1)
                        logger.info(f"Sleeping for {sleep_time}s before retrying...")
                        time.sleep(sleep_time)
                    else:
                        logger.error(f"Batch {batch_idx+1} failed completely after {max_retries} attempts.")
                        # Append mock dataframe to avoid alignment issues
                        mock_data = []
                        for item in batch_data:
                            mock_data.append({
                                "user_input": item["user_input"],
                                "response": item["response"],
                                "retrieved_contexts": item["retrieved_contexts"],
                                "reference": item["reference"],
                                "faithfulness": 0.0,
                                "answer_relevancy": 0.0,
                                "context_precision": 0.0
                            })
                        dfs.append(pd.DataFrame(mock_data))
            
            if batch_idx < total_batches - 1:
                # 2-second breathing room sleep between batches to let the API chill
                time.sleep(2)
                
        eval_duration = time.time() - eval_start
        logger.info(f"✅ Ragas evaluation completed in {eval_duration:.2f}s!")
        
        # Combine all batch dataframes
        scores_df = pd.concat(dfs, ignore_index=True)
        
        # Enrich detailed_results with Ragas scores
        for idx, row in scores_df.iterrows():
            detailed_results[idx]["faithfulness"] = round(float(row.get("faithfulness", 0.0)), 3)
            detailed_results[idx]["answer_relevancy"] = round(float(row.get("answer_relevancy", 0.0)), 3)
            detailed_results[idx]["context_precision"] = round(float(row.get("context_precision", 0.0)), 3)

        # Calculate averages
        avg_faithfulness = statistics.mean([r.get("faithfulness", 0.0) for r in detailed_results if "faithfulness" in r])
        avg_answer_relevancy = statistics.mean([r.get("answer_relevancy", 0.0) for r in detailed_results if "answer_relevancy" in r])
        avg_context_precision = statistics.mean([r.get("context_precision", 0.0) for r in detailed_results if "context_precision" in r])
        avg_latency = statistics.mean([r.get("latency_sec", 0.0) for r in detailed_results if "latency_sec" in r])

        # Build comprehensive report
        timestamp = int(time.time())
        report = {
            "timestamp": datetime.now().isoformat(),
            "case_file": str(case_file) if case_file else "Live Query Run",
            "total_cases_evaluated": len(evaluation_data),
            "averages": {
                "faithfulness": round(avg_faithfulness, 4),
                "answer_relevancy": round(avg_answer_relevancy, 4),
                "context_precision": round(avg_context_precision, 4),
                "latency_sec": round(avg_latency, 2)
            },
            "results": detailed_results
        }

        # 5. Save detailed JSON report
        report_path = self.results_dir / f"ragas_report_{timestamp}.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        # 6. Generate human-readable summary Markdown
        summary_path = self.results_dir / f"ragas_summary_{timestamp}.md"
        summary_md = self._generate_markdown_summary(report)
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write(summary_md)

        # Log completion
        logger.info(f"🎉 Evaluation completed! Results saved:")
        logger.info(f"   - JSON Report: {report_path}")
        logger.info(f"   - Markdown Summary: {summary_path}")
        
        # Display ascii summary dashboard
        self._print_terminal_dashboard(report)
        
        return report

    def _generate_markdown_summary(self, report: Dict[str, Any]) -> str:
        """Generates a high-quality, professional markdown report summary."""
        avg = report["averages"]
        
        md = f"""# RAG Pipeline Quality Evaluation Report (Ragas)

**Evaluation Date**: {report["timestamp"]}  
**Test Case File**: `{report["case_file"]}`  
**Evaluator Model**: `{self.evaluator_model}`  
**Total Scored Cases**: {report["total_cases_evaluated"]}  

---

## 📊 Summary Performance Indicators

| Metric | Target | Evaluated Score | Rating | Description |
| :--- | :---: | :---: | :---: | :--- |
| **Faithfulness** | `> 0.85` | **{avg["faithfulness"]:.2f}** | {'🟢 Excellent' if avg["faithfulness"] >= 0.85 else '🟡 Needs Work'} | Measures if generated answers stay 100% grounded in retrieved contexts without hallucinations. |
| **Answer Relevancy** | `> 0.85` | **{avg["answer_relevancy"]:.2f}** | {'🟢 Excellent' if avg["answer_relevancy"] >= 0.85 else '🟡 Needs Work'} | Measures whether the response directly addresses the user query. |
| **Context Precision** | `> 0.80` | **{avg["context_precision"]:.2f}** | {'🟢 Excellent' if avg["context_precision"] >= 0.80 else '🟡 Needs Work'} | Evaluates the quality of retrieved contexts from GraphRAG (noise level). |
| **Avg Pipeline Latency** | `< 4.50s` | **{avg["latency_sec"]:.2f}s** | {'🟢 Good' if avg["latency_sec"] <= 4.5 else '🔴 High Latency'} | Time to fetch contexts and complete agent reasoning turns. |

---

## 🔍 Per-Query Breakdown & Detailed Scores

Below are the computed Ragas scores for each evaluated RAG scenario:

| ID | Query | Faithfulness | Answer Relevancy | Context Precision | Latency | Source |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
"""
        for r in report["results"]:
            if "error" in r:
                md += f"| `{r['id']}` | {r['query']} | *Error* | *Error* | *Error* | - | *Failed to process: {r['error']}* |\n"
                continue
                
            query_short = r["query"][:60] + "..." if len(r["query"]) > 60 else r["query"]
            md += f"| `{r['id']}` | {query_short} | **{r.get('faithfulness', 0.0):.2f}** | **{r.get('answer_relevancy', 0.0):.2f}** | **{r.get('context_precision', 0.0):.2f}** | {r['latency_sec']}s | *{r['gold_source'][:35]}* |\n"
            
        md += """
---
*Report generated automatically by Antigravity Ragas Evaluator core.*
"""
        return md

    def _print_terminal_dashboard(self, report: Dict[str, Any]):
        """Prints a gorgeous dashboard directly into terminal."""
        avg = report["averages"]
        print("\n" + "="*80)
        print(" 🎯 RAGAS EVALUATION METRICS DASHBOARD ")
        print("="*80)
        print(f" Timestamp:      {report['timestamp']}")
        print(f" Scored Cases:   {report['total_cases_evaluated']}")
        print("-"*80)
        print(f" 🟢 Faithfulness:      {avg['faithfulness']:.3f}  (Target: >0.850)")
        print(f" 🟢 Answer Relevancy:  {avg['answer_relevancy']:.3f}  (Target: >0.850)")
        print(f" 🟢 Context Precision: {avg['context_precision']:.3f}  (Target: >0.800)")
        print(f" ⚡ Avg Latency:       {avg['latency_sec']:.2f}s")
        print("="*80 + "\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Evaluate GraphRAG Legal Pipeline with Ragas")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of RAG cases to evaluate (default: all)")
    parser.add_argument("--model", type=str, default="gemini-2.5-flash", help="Evaluator model to use (default: gemini-2.5-flash)")
    parser.add_argument("--file", type=str, default=None, help="Custom test cases JSON file path (defaults to agent_cases.json)")
    parser.add_argument("--query", type=str, default=None, help="Evaluate a single live query from the command line")
    parser.add_argument("--batch-size", type=int, default=2, help="Number of cases to evaluate simultaneously in Ragas (default: 2)")
    args = parser.parse_args()

    evaluator = RagasEvaluator(evaluator_model=args.model, batch_size=args.batch_size)
    
    if args.query:
        asyncio.run(evaluator.evaluate_rag_pipeline(live_query=args.query))
    else:
        case_file_path = args.file or str(Path(project_root) / "eval" / "cases" / "agent_cases.json")
        # Run evaluation asynchronously
        asyncio.run(evaluator.evaluate_rag_pipeline(case_file_path, max_cases=args.limit))
