from src.services.query_analyzer import QueryFilterExtractor, QueryFilterGate, GateState

def test_analyzer():
    extractor = QueryFilterExtractor()
    gate = QueryFilterGate()
    
    test_queries = [
        "Thông tư năm 2021 của Bộ Tài chính quy định về giáo dục",
        "Quyết định 12/2006/QĐ-BGDĐT về tuyển sinh lớp 10",
        "Nghị định quy định về đất đai tại Đồng Tháp",
        "Văn bản nào còn hiệu lực về bảo hiểm xã hội?",
        "Chào bạn, bạn có khỏe không?",
        "Quy định về rừng tại Cà Mau năm 2023 hết hiệu lực",
        "TT 83/2021/TT-BTC",
        "Nghị định 100/2024/NĐ-CP mới nhất",
        "Quy định về môi trường tại Hà Nội đang áp dụng",
        "Văn bản bị bãi bỏ năm 2019"
    ]
    
    print(f"{'QUERY':<50} | {'YEAR':<5} | {'TYPE':<10} | {'SCOPE':<10} | {'GATE':<10}")
    print("-" * 110)
    
    for q in test_queries:
        fields = extractor.extract(q)
        state = gate.decide(fields)
        
        year = str(fields['year']) if fields['year'] else ""
        doc_type = fields['doc_type'] or ""
        scope = fields['scope'] or ""
        
        print(f"{q[:50]:<50} | {year:<5} | {doc_type:<10} | {scope:<10} | {state.value:<10}")

if __name__ == "__main__":
    test_analyzer()
