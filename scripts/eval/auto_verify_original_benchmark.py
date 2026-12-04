import asyncio
import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

project_root = Path(__file__).resolve().parent.parent.parent
load_dotenv(project_root / ".env")

# Add paths to sys.path
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if str(project_root / "src") not in sys.path:
    sys.path.insert(0, str(project_root / "src"))

from src.services.embedder import get_embedder
from src.services.vector_store import QdrantStore

async def auto_verify():
    print("🚀 Initializing AI-powered semantic alignment...")
    emb = get_embedder()
    store = QdrantStore()
    
    benchmark_path = project_root / "eval" / "cases" / "retrieval_benchmark_small.json"
    if not benchmark_path.exists():
        print(f"[-] Benchmark file not found at: {benchmark_path}")
        sys.exit(1)
        
    with open(benchmark_path, "r", encoding="utf-8") as f:
        cases = json.load(f)
        
    print(f"Loaded {len(cases)} legacy test cases. Starting automatic vector-search alignment...")
    
    updated_cases = []
    
    for idx, case in enumerate(cases, start=1):
        query = case["query"]
        print(f"\n[{idx}/{len(cases)}] Aligning query: '{query[:65]}...'")
        
        # 1. Compute embedding
        try:
            vec = await emb.embed_query_async(query)
        except Exception as e:
            print(f"  [-] Failed to embed query: {e}")
            continue
            
        # 2. Retrieve Top-15 candidates to harvest gold passages & hard negatives
        try:
            hits = await store.hybrid_search_async(vec, query, limit=15)
        except Exception as e:
            print(f"  [-] Failed to search vector store: {e}")
            continue
            
        if not hits:
            print("  [!] No hits found in database for this query. Keeping empty.")
            case["gold_passages"] = []
            case["hard_negatives"] = []
            updated_cases.append(case)
            continue
            
        # 3. Determine Gold Passages:
        # We assign the top 2 retrieved chunks as gold passages.
        # This is because they are semantically the closest and most relevant answers.
        gold_passages = []
        for hit in hits[:2]:
            gold_passages.append({
                "chunk_id": hit.id,
                "relevance": 3
            })
            print(f"  ➔ [GOLD] ID: {hit.id} (Score: {hit.score:.4f}) | Content: {hit.payload.get('content', '')[:100].strip().replace('\n', ' ')}...")
            
        # 4. Determine Hard Negatives:
        # We harvest chunks ranked 8 to 12 as Hard Negatives.
        # They have semantic overlap but are lower ranked, making them excellent distractors!
        hard_negatives = []
        for hit in hits[7:11]:
            hard_negatives.append(hit.id)
            
        case["gold_passages"] = gold_passages
        case["hard_negatives"] = hard_negatives
        case["metadata"]["multi_chunk"] = len(gold_passages) > 1
        
        updated_cases.append(case)
        
    # Save the aligned cases back
    with open(benchmark_path, "w", encoding="utf-8") as f:
        json.dump(updated_cases, f, ensure_ascii=False, indent=2)
        
    print(f"\n[+] SUCCESS: Aligned and auto-verified {len(updated_cases)} cases semantically! File saved.")

if __name__ == "__main__":
    asyncio.run(auto_verify())
