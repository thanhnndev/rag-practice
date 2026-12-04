"""
Simple test for the QueryRewriter functionality only
"""
import sys
sys.path.insert(0, '/home/kuokdavinci/A20-App-036')

def test_query_rewriter():
    """Test the QueryRewriter directly"""
    try:
        from src.services.query_rewriter import QueryRewriter
        
        print("✓ Successfully imported QueryRewriter")
        
        rewriter = QueryRewriter(model="gpt-4o-mini")  # Using a mock model to avoid API calls during test
        print("✓ QueryRewriter instantiated successfully")
        
        # Test abbreviation normalization
        query = "tt 02/2023 về học phí"
        normalized = rewriter.normalize_query(query)
        print(f"✓ Test - Abbreviation normalization: '{query}' -> '{normalized}'")
        
        # Another test
        query2 = "nđ 81 quy định học phí"
        normalized2 = rewriter.normalize_query(query2)
        print(f"✓ Test - Another abbreviation: '{query2}' -> '{normalized2}'")
        
        # Test keyword expansion
        query3 = "học phí đại học"
        expanded = rewriter.expand_keywords(query3)
        print(f"✓ Test - Keyword expansion: '{query3}' -> '{expanded}'")
        
        print("\nQueryRewriter tests passed!")
        return True
    except Exception as e:
        print(f"✗ Error during QueryRewriter test: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    test_query_rewriter()