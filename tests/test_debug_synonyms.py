"""
Debug the synonym expansion logic
"""
def debug_synonyms():
    synonym_dict = {
        "thành lập": ["thành lập", "mở", "thành lập mới"],
        "kiểm định": ["kiểm định", "đánh giá chất lượng"],
        "giảng viên": ["giảng viên", "giáo viên"],
        "đào tạo": ["đào tạo", "huấn luyện", "bồi dưỡng"],
        "học phí": ["học phí", "tiền học", "kinh phí đào tạo"],
        "miễn giảm": ["miễn giảm", "ưu đãi", "chế độ chính sách"],
        "tuyển sinh": ["tuyển sinh", "xét tuyển", "nhập học"],
        "văn bằng": ["văn bằng", "bằng cấp", "chứng chỉ"],
        "biên chế": ["biên chế", "hợp đồng", "vị trí việc làm"]
    }

    query = "học phí đại học"
    words = query.split()
    print(f"Original words: {words}")

    expanded = []
    for w in words:
        expanded.append(w)
        if w in synonym_dict:
            print(f"Word '{w}' found in synonym dict: {synonym_dict[w]}")
            # Chỉ lấy tối đa 2 từ đồng nghĩa để tránh noise
            syns = synonym_dict[w][:2]
            print(f"Taking first 2 synonyms: {syns}")
            expanded.extend(syns)
        else:
            print(f"Word '{w}' not found in synonym dict")
    
    result = " ".join(list(dict.fromkeys(expanded)))
    print(f"Final result: {result}")

debug_synonyms()