"""
Test suite for cascading integration flow (FAQ -> Router -> Agent)
Testing the flow where queries are first checked against FAQ, then routed, then sent to agent
"""
import pytest
from unittest.mock import Mock, patch
from src.services.route_handler import RouteHandler
from src.services.faq_store import FAQStore
from src.services.semantic_router import SemanticRouter, Intent


class TestCascadingFlow:
    """Test cases for the cascading flow: FAQ -> Router -> Agent"""

    def test_faq_match_returns_immediate_response(self):
        """Test that FAQ matches return immediate response without calling agent"""
        # Arrange
        mock_faq_store = Mock(spec=FAQStore)
        mock_faq_store.lookup.return_value = ("Đây là câu trả lời FAQ", 0.95)
        
        route_handler = RouteHandler()
        route_handler.faq_store = mock_faq_store
        route_handler.semantic_router = Mock(spec=SemanticRouter)
        route_handler.semantic_router.detect_intent_rule_based.return_value = None
        
        # Act
        response, intent, confidence = route_handler.handle("faq question", has_context=False)
        
        # Assert
        assert response == "Đây là câu trả lời FAQ"
        assert intent == "FAQ"
        assert confidence == 0.95
        # Ensure semantic router was not called for FAQ match
        route_handler.semantic_router.route.assert_not_called()

    def test_oos_query_returns_instruction_without_agent_call(self):
        """Test that OOS (Out of Scope) queries return instruction without calling agent"""
        # Arrange
        mock_faq_store = Mock(spec=FAQStore)
        mock_faq_store.lookup.return_value = (None, 0.0)
        
        mock_semantic_router = Mock(spec=SemanticRouter)
        mock_semantic_router.detect_intent_rule_based.return_value = None
        mock_semantic_router.route.return_value = (Intent.OUT_OF_SCOPE, 0.85)
        
        route_handler = RouteHandler()
        route_handler.faq_store = mock_faq_store
        route_handler.semantic_router = mock_semantic_router
        
        # Act
        response, intent, confidence = route_handler.handle("out of scope query", has_context=False)
        
        # Assert
        assert response == ""  # soft OOS: the agent declines politely
        assert intent == "OOS:OUT_OF_SCOPE"
        assert confidence == 0.85

    def test_chitchat_query_returns_instruction_without_agent_call(self):
        """Test that chitchat queries return instruction without calling agent"""
        # Arrange
        mock_faq_store = Mock(spec=FAQStore)
        mock_faq_store.lookup.return_value = (None, 0.0)
        
        mock_semantic_router = Mock(spec=SemanticRouter)
        mock_semantic_router.detect_intent_rule_based.return_value = None
        mock_semantic_router.route.return_value = (Intent.CHITCHAT, 0.75)
        
        route_handler = RouteHandler()
        route_handler.faq_store = mock_faq_store
        route_handler.semantic_router = mock_semantic_router
        
        # Act
        response, intent, confidence = route_handler.handle("hello how are you", has_context=False)
        
        # Assert
        assert intent == "CHITCHAT:CHITCHAT"
        assert confidence == 0.75
        assert response == ""

    def test_short_vietnamese_greeting_routes_to_chitchat(self):
        """Short greetings should not be treated as ambiguous legal queries."""
        with patch("src.services.semantic_router.Embedder"), patch.object(
            SemanticRouter, "_initialize_references", return_value=None
        ):
            router = SemanticRouter()

        assert router.detect_intent_rule_based("Xin chào bạn") == Intent.CHITCHAT

    def test_legal_query_returns_empty_with_legal_intent(self):
        """Test that legal queries return empty response with legal intent (to be processed by agent)"""
        # Arrange
        mock_faq_store = Mock(spec=FAQStore)
        mock_faq_store.lookup.return_value = (None, 0.0)
        
        mock_semantic_router = Mock(spec=SemanticRouter)
        mock_semantic_router.detect_intent_rule_based.return_value = None
        mock_semantic_router.route.return_value = (Intent.LEGAL_EDU, 0.90)
        
        route_handler = RouteHandler()
        route_handler.faq_store = mock_faq_store
        route_handler.semantic_router = mock_semantic_router
        
        # Act
        response, intent, confidence = route_handler.handle("What are the regulations for tuition fees?", has_context=False)
        
        # Assert
        assert response == ""  # Empty response for legal queries - agent will handle
        assert intent == "LEGAL:LEGAL_EDU"
        assert confidence == 0.90

    def test_low_confidence_faq_does_not_return_answer(self):
        """Test that low confidence FAQ matches do not return answers, continue to router"""
        # Arrange
        mock_faq_store = Mock(spec=FAQStore)
        mock_faq_store.lookup.return_value = ("Low confidence answer", 0.6)  # Below threshold of 0.75
        
        mock_semantic_router = Mock(spec=SemanticRouter)
        mock_semantic_router.detect_intent_rule_based.return_value = None
        mock_semantic_router.route.return_value = (Intent.LEGAL_EDU, 0.85)
        
        route_handler = RouteHandler()
        route_handler.faq_store = mock_faq_store
        route_handler.semantic_router = mock_semantic_router
        
        # Act
        response, intent, confidence = route_handler.handle("low confidence query", has_context=False)
        
        # Assert
        assert response == ""  # Should not return FAQ answer
        assert intent == "LEGAL:LEGAL_EDU"  # Should go to legal flow
        assert confidence == 0.85  # Should use router confidence