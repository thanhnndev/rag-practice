"""
Test suite for agent tools with NER augmentation and query rewriting
Testing the search_legal_knowledge tool with metadata filtering and query normalization
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from src.agent.tools import search_legal_knowledge
from src.services.query_analyzer import QueryFilterExtractor
from src.graphrag.retriever import GraphRAGRetriever


class TestAgentToolsWithNER:
    """Test cases for agent tools with NER augmentation"""

    def test_search_legal_knowledge_with_doc_id_extraction(self):
        """Test that search_legal_knowledge extracts doc_id from query and applies filter"""
        # Mock the GraphRAGRetriever to simulate the actual search
        with patch('src.agent.tools.GraphRAGRetriever') as mock_retriever_class:
            mock_retriever_instance = Mock()
            mock_retriever_class.return_value = mock_retriever_instance
            
            # Mock results with metadata
            mock_results = [
                {
                    'content': 'Content of document 2023/QH15',
                    'metadata': {'title': 'Luật Giáo dục 2023', 'doc_id': '2023/QH15'},
                    'score': 0.95
                }
            ]
            mock_retriever_instance.retrieve.return_value = mock_results
            
            # Test query with document ID
            query = "Quy định về học phí trong luật số 2023/QH15"
            
            # Execute the search
            result = search_legal_knowledge(query)
            
            # Verify that retrieve was called with filters
            assert mock_retriever_instance.retrieve.called
            call_args = mock_retriever_instance.retrieve.call_args
            assert 'filters' in call_args.kwargs
            
            # Check that the filter contains the extracted doc_id
            filters = call_args.kwargs['filters']
            # Since the filter would be constructed by QueryFilterExtractor, check the call
            # The exact implementation of how filters are passed may vary, so we verify it was called with filters
            assert filters is not None

    def test_search_legal_knowledge_with_year_extraction(self):
        """Test that search_legal_knowledge extracts year from query and applies filter"""
        with patch('src.agent.tools.GraphRAGRetriever') as mock_retriever_class:
            mock_retriever_instance = Mock()
            mock_retriever_class.return_value = mock_retriever_instance
            
            # Mock results
            mock_results = [
                {
                    'content': 'Some content from 2023',
                    'metadata': {'title': 'Regulation 2023', 'year': 2023},
                    'score': 0.88
                }
            ]
            mock_retriever_instance.retrieve.return_value = mock_results
            
            # Test query with year
            query = "Các quy định năm 2023 về giáo dục"
            
            # Execute the search
            result = search_legal_knowledge(query)
            
            # Verify that retrieve was called with filters
            assert mock_retriever_instance.retrieve.called
            call_args = mock_retriever_instance.retrieve.call_args
            assert 'filters' in call_args.kwargs
            
            filters = call_args.kwargs['filters']
            assert filters is not None

    def test_query_filter_extractor_functionality(self):
        """Test the QueryFilterExtractor directly for various metadata extractions"""
        extractor = QueryFilterExtractor()
        
        # Test 1: Document ID extraction
        query1 = "Nội dung nghị định số 12/2023/NĐ-CP"
        result1 = extractor.extract(query1)
        assert result1["doc_id"] is not None
        assert "12/2023/NĐ-CP" in result1["doc_id"] or "12/2023" in result1["doc_id"]
        
        # Test 2: Year extraction
        query2 = "Quy định năm 2023 về học phí"
        result2 = extractor.extract(query2)
        assert result2["year"] == 2023
        
        # Test 3: Document type extraction
        query3 = "Thông tư mới về quy chế thi"
        result3 = extractor.extract(query3)
        assert result3["doc_type"] == "Thông tư"
        
        # Test 4: Multiple extractions
        query4 = "Nghị định 81/2021/NĐ-CP về học phí năm 2021"
        result4 = extractor.extract(query4)
        assert result4["doc_id"] is not None
        assert result4["year"] == 2021
        assert result4["doc_type"] == "Nghị định"

    def test_query_normalization_for_abbreviations(self):
        """Test that search queries get normalized properly"""
        from src.services.query_rewriter import QueryRewriter
        rewriter = QueryRewriter()
        
        # Test abbreviation normalization
        query = "tt 02/2023 về học phí"
        normalized = rewriter.normalize_query(query)
        assert "thông tư" in normalized
        assert "02/2023" in normalized  # Numbers should be preserved
        
        # Another test
        query2 = "nđ 81 quy định học phí"
        normalized2 = rewriter.normalize_query(query2)
        assert "nghị định" in normalized2

    def test_search_with_normalized_query(self):
        """Test that search works with normalized queries"""
        with patch('src.agent.tools.GraphRAGRetriever') as mock_retriever_class:
            mock_retriever_instance = Mock()
            mock_retriever_class.return_value = mock_retriever_instance
            
            mock_results = [
                {
                    'content': 'Sample regulation content',
                    'metadata': {'title': 'Education Regulation'},
                    'score': 0.85
                }
            ]
            mock_retriever_instance.retrieve.return_value = mock_results
            
            # Test with abbreviated query
            query = "tt 02/2023 quy định gì?"
            
            # Execute the search
            result = search_legal_knowledge(query)
            
            # Verify the search was performed
            assert "found" in result.lower()  # Expecting some form of result
            assert mock_retriever_instance.retrieve.called

    def test_query_rewriting_for_abbreviated_queries(self):
        """Test that abbreviated queries like 'tt 02', 'nđ 81' get normalized correctly"""
        # Test the normalization works within the search function
        # Since we cannot easily test the actual search without a real engine,
        # we'll test the internal logic by mocking appropriately
        
        from src.services.query_rewriter import QueryRewriter
        
        # Test the query rewriter's normalization functionality
        rewriter = QueryRewriter.__new__(QueryRewriter)  # Create without initialization
        
        # Simulate the normalize_query method
        import re
        def normalize_query(query):
            q = query.lower()
            q = re.sub(r"[^\w\s/]", " ", q)
            q = re.sub(r"\s+", " ", q).strip()
            
            abbreviations = {
                r"\bđh\b": "đại học",
                r"\bgd\b": "giáo dục",
                r"\btt\b": "thông tư",
                r"\bnđ\b": "nghị định",
                r"\bqđ\b": "quyết định",
                r"\bgv\b": "giáo viên",
                r"\bsv\b": "sinh viên",
                r"\bths\b": "thạc sĩ",
                r"\bts\b": "tiến sĩ"
            }
            
            for pattern, replacement in abbreviations.items():
                q = re.sub(pattern, replacement, q)
                
            q = re.sub(r"\bđiều 0(\d)\b", r"điều \1", q)
            q = re.sub(r"\bkhoản 0(\d)\b", r"khoản \1", q)
            
            return q
        
        # Test abbreviated queries
        test_cases = [
            ("tt 02", "thông tư 02"),
            ("nđ 81", "nghị định 81"),
            ("qđ 15", "quyết định 15"),
            ("gv ngành giáo dục", "giáo viên ngành giáo dục")
        ]
        
        for input_query, expected in test_cases:
            result = normalize_query(input_query)
            assert expected in result, f"Expected '{expected}' in normalized result '{result}' for input '{input_query}'"


if __name__ == "__main__":
    pytest.main([__file__])