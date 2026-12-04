import json

def fix_benchmark_bugs():
    path = "data/eval/retrieval_benchmark_small.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    for case in data:
        if case["id"] in ["legal_11", "legal_11_para"]:
            case["evaluation"]["expect_empty"] = False
            print(f"Fixed bug in {case['id']}: set expect_empty=False")

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Benchmark bugs fixed.")

if __name__ == "__main__":
    fix_benchmark_bugs()
