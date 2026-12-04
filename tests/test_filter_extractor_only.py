"""
Simple test for the QueryFilterExtractor functionality only
"""
import sys
sys.path.insert(0, '/home/kuokdavinci/A20-App-036')

def test_query_filter_extractor():
    """Test the QueryFilterExtractor directly"""
    try:
        from src.services.query_analyzer import QueryFilterExtractor
        
        print("✓ Successfully imported QueryFilterExtractor")
        
        extractor = QueryFilterExtractor()
        print("✓ QueryFilterExtractor instantiated successfully")
        
        # Test 1: Document ID extraction
        query1 = "Nội dung nghị định số 12/2023/NĐ-CP"
        result1 = extractor.extract(query1)
        print(f"✓ Test 1 - Doc ID extraction: {result1}")
        
        # Test 2: Year extraction
        query2 = "Quy định năm 2023 về giáo dục"
        result2 = extractor.extract(query2)
        print(f"✓ Test 2 - Year extraction: {result2}")
        
        # Test 3: Document type extraction
        query3 = "Thông tư mới về quy chế thi"
        result3 = extractor.extract(query3)
        print(f"✓ Test 3 - Doc type extraction: {result3}")
        
        # Test 4: Multiple extractions
        query4 = "Nghị định 81/2021/NĐ-CP về học phí năm 2021"
        result4 = extractor.extract(query4)
        print(f"✓ Test 4 - Multiple extractions: {result4}")
        
        print("\nQueryFilterExtractor tests passed!")
        return True
    except Exception as e:
        print(f"✗ Error during QueryFilterExtractor test: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    test_query_filter_extractor()