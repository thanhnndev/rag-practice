import json

def cleanup_benchmark_logic():
    path = "data/eval/retrieval_benchmark_small.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    # Danh sách các câu hỏi mập mờ hoặc sai scope cần trả về rỗng
    cleanup_ids = [
        "legal_11", "legal_11_para", 
        "howto_01", "howto_02", 
        "ambiguous_01", "ambiguous_02", "ambiguous_03",
        "clarify_01"
    ]
    
    for case in data:
        if case["id"] in cleanup_ids:
            # Xóa gold_passages vì đây là câu mập mờ
            case["gold_passages"] = []
            if "evaluation" not in case:
                case["evaluation"] = {}
            # Yêu cầu hệ thống trả về rỗng (Precision > Recall ảo)
            case["evaluation"]["expect_empty"] = True
            print(f"Cleaned up {case['id']}: Marked as ambiguous/expect_empty")

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Benchmark cleanup complete.")

if __name__ == "__main__":
    cleanup_benchmark_logic()
