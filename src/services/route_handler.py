"""Route handler for chat queries.

Flow:
1. Check FAQ Knowledge Base (direct answer if match)
2. Route Intent (SemanticRouter)
3. Return action (LEGAL → RAG, CHITCHAT → response, etc.)
"""

from typing import Optional, Tuple
import re
from src.services.faq_store import FAQStore
from src.services.semantic_router import get_semantic_router, Intent
from src.core.config import FAQ_SHORTCUT_THRESHOLD


class RouteHandler:
    def __init__(self):
        self.faq_store = FAQStore()
        self.semantic_router = get_semantic_router()
        
        self.faq_threshold = FAQ_SHORTCUT_THRESHOLD

    def handle(
        self, 
        query: str, 
        has_context: bool = False
    ) -> Tuple[str, str, float]:
        """
        Handle query and return (response, intent, confidence).
        
        Returns:
            response: Text response (either from FAQ or instruction to system)
            intent: Intent name (LEGAL, CHITCHAT, AMBIGUOUS, OOS)
            confidence: Confidence score
        """
        # Short-circuit: query có số hiệu/điều/khoản cụ thể → chắc chắn LEGAL, bỏ qua FAQ + semantic
        _is_highly_specific = bool(re.search(
            r"(\d+/\d+/[A-ZĐ\-]+|điều\s+\d+|khoản\s+\d+)",
            query.lower()
        ))
        if _is_highly_specific:
            return "", f"LEGAL:{Intent.LEGAL_EDU.name}", 0.95

        quick_intent = self.semantic_router.detect_intent_rule_based(query)

        if quick_intent == Intent.OUT_OF_SCOPE:
            # Soft-OOS: để agent tự xử lý với system prompt hướng dẫn từ chối lịch sự
            return "", f"OOS:{Intent.OUT_OF_SCOPE.name}", 0.90

        if quick_intent in (Intent.NON_LEGAL, Intent.CHITCHAT, Intent.CLARIFY):
            return "", f"CHITCHAT:{quick_intent.name}", 0.90

        faq_answer, faq_score = self.faq_store.lookup(query, threshold=self.faq_threshold)
        
        if faq_answer and faq_score >= self.faq_threshold:
            return faq_answer, "FAQ", faq_score
        
        route_result = self.semantic_router.route(query, has_context=has_context)
        intent, intent_score = route_result[0], route_result[1]
        
        if intent in (Intent.NON_LEGAL, Intent.CHITCHAT, Intent.CLARIFY):
            return "", f"CHITCHAT:{intent.name}", intent_score
        
        if intent == Intent.AMBIGUOUS:
            # Soft routing: Do not hard block. Instead, let the agent run a lightweight fallback RAG search
            return "", "AMBIGUOUS", intent_score
        
        if intent == Intent.OUT_OF_SCOPE:
            # Soft-OOS: để agent tự xử lý với system prompt hướng dẫn từ chối lịch sự
            return "", f"OOS:{Intent.OUT_OF_SCOPE.name}", intent_score
        
        # LEGAL - proceed with RAG
        return "", f"LEGAL:{intent.name}", intent_score


_handler: Optional[RouteHandler] = None


def get_route_handler() -> RouteHandler:
    global _handler
    if _handler is None:
        _handler = RouteHandler()
    return _handler