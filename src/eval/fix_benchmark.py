import json

def fix_benchmark_inconsistencies():
    path = "data/eval/retrieval_benchmark_small.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    fixed_count = 0
    for case in data:
        has_gold = any(p.get("chunk_id") is not None for p in case.get("gold_passages", []))
        expect_empty = case.get("evaluation", {}).get("expect_empty", False)
        
        # Case 1: Has gold but marked as expect_empty
        if has_gold and expect_empty:
            case["evaluation"]["expect_empty"] = False
            fixed_count += 1
            print(f"Fixed case {case['id']}: Has gold but was marked as expect_empty=True")
            
        # Case 2: No gold but expect_empty is False or missing
        # (Chỉ áp dụng cho các case có gold_passages=[{"chunk_id": null}])
        elif not has_gold and not expect_empty:
            if "evaluation" not in case:
                case["evaluation"] = {}
            case["evaluation"]["expect_empty"] = True
            fixed_count += 1
            print(f"Fixed case {case['id']}: No gold but was marked as expect_empty=False")

    if fixed_count > 0:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"Saved {fixed_count} fixes to {path}")
    else:
        print("No inconsistencies found.")

if __name__ == "__main__":
    fix_benchmark_inconsistencies()
