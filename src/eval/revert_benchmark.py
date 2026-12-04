import json

def revert_benchmark():
    path = "data/eval/retrieval_benchmark_small.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    revert_ids = ["legal_11", "howto_01", "howto_02", "clarify_01", "legal_11_para"]
    
    for case in data:
        if case["id"] == "legal_11" or case["id"] == "legal_11_para":
            case["evaluation"]["expect_empty"] = True
            print(f"Reverted {case['id']} to expect_empty=True")
        elif case["id"] in ["howto_01", "howto_02", "clarify_01"]:
            if "expect_empty" in case.get("evaluation", {}):
                del case["evaluation"]["expect_empty"]
                print(f"Reverted {case['id']} by removing expect_empty")

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Benchmark reverted.")

if __name__ == "__main__":
    revert_benchmark()
