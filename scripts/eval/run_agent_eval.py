import os
import json
import asyncio
import logging
import time
from typing import List, Dict
from datetime import datetime

# Import components
from src.agent.agent import LegalAgent
from src.services.route_handler import get_route_handler
from src.services.embedder import get_embedder
from src.services.reranker import get_reranker

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

async def run_evaluation(input_file: str, output_file: str):
    """Run evaluation on agent test cases and save results to JSON."""
    
    # Load test cases
    if not os.path.exists(input_file):
        logger.error(f"Input file not found: {input_file}")
        return

    with open(input_file, 'r', encoding='utf-8') as f:
        test_cases = json.load(f)

    logger.info(f"Loaded {len(test_cases)} test cases from {input_file}")
    
    agent = LegalAgent(model="qwen-max")
    route_handler = get_route_handler()
    
    logger.info("Pre-warming models...")
    _ = get_embedder()
    _ = get_reranker()
    logger.info("Models pre-warmed successfully.")
    
    results = []
    
    for case in test_cases:
        case_id = case['id']
        query = case['query']
        category = case['category']
        
        logger.info(f"[{case_id}] Running case: {query}")
        
        start_time = time.time()
        
        try:
            # 1. Cascading Flow (Fast Path)
            response, intent, confidence = route_handler.handle(query)
            
            is_fast_path = response != ""
            final_response = response
            
            # 2. Agent Path (if not handled by fast path)
            ttft = 0
            if not is_fast_path:
                logger.info(f"[{case_id}] Routing to Agent (Intent: {intent})")
                
                # Use stream to measure TTFT (Time To First Token)
                final_response = ""
                for i, chunk in enumerate(agent.run_stream(query)):
                    if i == 0:
                        ttft = time.time() - start_time
                    final_response += chunk
                
                if ttft == 0:
                    ttft = time.time() - start_time
            else:
                ttft = time.time() - start_time
            
            latency = time.time() - start_time
            
            # Record result
            result_entry = {
                "id": case_id,
                "category": category,
                "query": query,
                "description": case.get('description', ''),
                "intent": intent,
                "confidence": confidence,
                "is_fast_path": is_fast_path,
                "response": final_response,
                "latency_sec": round(latency, 2),
                "ttft_sec": round(ttft, 2),
                "timestamp": datetime.now().isoformat()
            }
            
            results.append(result_entry)
            logger.info(f"[{case_id}] Completed in {latency:.2f}s")
            
        except Exception as e:
            logger.error(f"[{case_id}] Error: {e}")
            results.append({
                "id": case_id,
                "query": query,
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })

    # Save results
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        
    logger.info(f"Evaluation complete. Results saved to {output_file}")

if __name__ == "__main__":
    # Paths
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    INPUT_PATH = os.path.join(BASE_DIR, "eval/cases/agent_cases.json")
    OUTPUT_PATH = os.path.join(BASE_DIR, "eval_results/agent_eval_results.json")
    
    asyncio.run(run_evaluation(INPUT_PATH, OUTPUT_PATH))
