"""
Simple verification script for cascading flow
"""
import sys
import os

# Add project root to path
sys.path.insert(0, '/home/kuokdavinci/A20-App-036')

def test_cascading_flow():
    """Manually test the cascading flow"""
    try:
        from src.services.route_handler import RouteHandler
        from src.services.faq_store import FAQStore
        from src.services.semantic_router import SemanticRouter, Intent
        
        print("✓ Successfully imported RouteHandler, FAQStore, and SemanticRouter")
        
        # Test 1: Check if RouteHandler initializes correctly
        handler = RouteHandler()
        print("✓ RouteHandler initialized successfully")
        
        # Test 2: Check the basic handle method signature
        response, intent, confidence = handler.handle("test query")
        print(f"✓ Basic handle call works. Response: '{response[:50]}...', Intent: {intent}, Confidence: {confidence}")
        
        print("\nCascading flow verification passed!")
        return True
    except Exception as e:
        print(f"✗ Error during verification: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    test_cascading_flow()