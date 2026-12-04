import json

def finalize_benchmark_standard():
    path = "data/eval/retrieval_benchmark_small.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    oos_ids = ["ambiguous_01", "ambiguous_02", "ambiguous_03", "howto_01", "howto_02", "clarify_01"]
    
    for case in data:
        if case["id"] in oos_ids:
            if "evaluation" not in case:
                case["evaluation"] = {}
            case["evaluation"]["expect_empty"] = True
            print(f"Standardized {case['id']}: expect_empty=True")

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Benchmark standardization complete.")

if __name__ == "__main__":
    finalize_benchmark_standard()
