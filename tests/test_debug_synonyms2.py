"""
Debug the synonym expansion logic for single word
"""
def debug_synonyms_single():
    synonym_dict = {
        "học phí": ["học phí", "tiền học", "kinh phí đào tạo"],
    }

    query = "học phí"
    words = query.split()
    print(f"Original words: {words}")

    expanded = []
    for w in words:
        expanded.append(w)
        if w in synonym_dict:
            print(f"Word '{w}' found in synonym dict: {synonym_dict[w]}")
            # Chỉ lấy tối đa 2 từ đồng nghĩa để tránh noise
            syns = synonym_dict[w][:2]  # Take first 2: ["học phí", "tiền học"]
            print(f"Taking first 2 synonyms: {syns}")
            expanded.extend(syns)
        else:
            print(f"Word '{w}' not found in synonym dict. Keys: {list(synonym_dict.keys())}")
    
    print(f"Expanded list before deduplication: {expanded}")
    result = " ".join(list(dict.fromkeys(expanded)))
    print(f"Final result: {result}")

debug_synonyms_single()