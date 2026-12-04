import json
from qdrant_client import QdrantClient

def check_gold_ids():
    client = QdrantClient("localhost", port=27453)
    collection_name = "legal_docs"
    
    with open("data/eval/retrieval_benchmark_small.json", "r", encoding="utf-8") as f:
        test_cases = json.load(f)
        
    missing_ids = []
    total_golds = 0
    
    for case in test_cases:
        gold_ids = [p["chunk_id"] for p in case.get("gold_passages", []) if p["chunk_id"]]
        for gid in gold_ids:
            total_golds += 1
            try:
                res = client.retrieve(collection_name=collection_name, ids=[gid])
                if not res:
                    missing_ids.append({"case_id": case["id"], "missing_gold": gid})
            except Exception as e:
                print(f"Error checking {gid}: {e}")
                
    print(f"Checked {total_golds} gold IDs.")
    if missing_ids:
        print(f"Found {len(missing_ids)} missing gold IDs in Qdrant!")
        for m in missing_ids[:10]:
            print(m)
    else:
        print("All gold IDs exist in Qdrant.")

if __name__ == "__main__":
    check_gold_ids()
