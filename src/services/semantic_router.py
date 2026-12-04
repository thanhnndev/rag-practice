import json
import hashlib
import logging
import os
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import re

logger = logging.getLogger(__name__)
from src.services.embedder import Embedder
from src.core.logging import get_logger

logger = get_logger(component="semantic_router")

class Intent(str, Enum):
    LEGAL_EDU = "legal_edu"
    AMBIGUOUS = "ambiguous"
    NON_LEGAL = "non_legal"
    CLARIFY = "clarify"
    CHITCHAT = "chitchat"
    OUT_OF_SCOPE = "out_of_scope"

class SemanticRouter:
    def __init__(self):
        self.embedder = Embedder()
        
        self.thresholds = {
            Intent.LEGAL_EDU: 0.65,
            Intent.NON_LEGAL: 0.60,
            Intent.AMBIGUOUS: 0.65,
            Intent.CLARIFY: 0.60,
            Intent.CHITCHAT: 0.65
        }
        
        # Rule-based patterns
        self.legal_keywords = [
            r"điều", r"khoản", r"nghị định", r"thông tư", r"luật",
            r"quy định", r"trách nhiệm", r"căn cứ", r"quyết định",
            r"chính sách", r"mức chi", r"xử phạt", r"đào tạo",
            r"bồi dưỡng", r"thăng hạng", r"chức danh", r"viên chức", r"học phí",
            r"phụ cấp", r"biên chế", r"tuyển sinh", r"xét tuyển", r"tốt nghiệp",
            r"giáo viên", r"giảng viên", r"học sinh", r"sinh viên", r"mầm non",
            r"tiểu học", r"trung học", r"phổ thông", r"đại học", r"quyền lợi",
            r"nghĩa vụ", r"khen thưởng", r"kỷ luật", r"nghỉ phép", r"lương",
            r"tuổi dự tuyển", r"kiểm tra", r"thực hành", r"học bổng", r"hòa giải", r"thủ tục",
            r"văn bản", r"pháp luật", r"số hiệu", r"ban hành", r"áp dụng",
            r"nhà giáo", r"giáo dục", r"người học", r"nhà trường"
        ]
        # Topics that keep a question in scope even if it also hits an out-of-scope word
        # ("xây dựng chương trình giáo dục").
        self.education_keywords = [
            r"giáo dục", r"nhà giáo", r"giáo viên", r"giảng viên", r"học sinh", r"sinh viên",
            r"người học", r"nhà trường", r"mầm non", r"đại học", r"đào tạo",
        ]
        self.broad_legal_keywords = [
            r"luật giáo dục", r"quy định chung", r"cho tôi hỏi về luật",
            r"vấn đề giáo dục", r"quy định hiện hành", r"văn bản pháp luật",
            r"học bổng", r"miễn giảm học phí", r"tiền lương",
            r"đào tạo bồi dưỡng", r"phụ cấp", r"thăng hạng", r"tiêu chuẩn",
            r"văn bản"
        ]
        self.oos_keywords = [
            r"thời tiết", r"nấu ăn", r"nấu cơm", r"bóng đá", r"giá vàng",
            r"mua sắm", r"điện thoại", r"phim", r"ca nhạc", r"giải trí",
            r"tư vấn tình cảm", r"chuyện cười", r"giấy phép xây dựng", r"xây dựng",
            r"nhà đất", r"bất động sản", r"đất đai", r"hình sự", r"dân sự", r"luật hình sự",
            r"giao thông", r"bằng lái", r"xử phạt giao thông",
            r"lễ hội", r"ngày hội", r"tet", r"tết nguyên đán", r"trung thu",
            r"giáng sinh", r"noel", r"valentine", r"halloween"
        ]
        self.system_howto_keywords = [
            r"hướng dẫn sử dụng", r"cách dùng", r"dùng như thế nào",
            r"bạn làm được gì", r"giúp tôi dùng hệ thống", r"làm thế nào để"
        ]
        self.chitchat_patterns = [
            r"\bchào\b", r"\bhello\b", r"\bhi\b", r"xin chào", r"chào buổi", r"good morning",
            r"bạn tên", r"bạn là ai", r"giới thiệu", r"bạn có thể", r"làm được",
            r"tạm biệt", r"\bbye\b", r"\bthanks\b", r"cảm ơn", r"thank you",
            r"\bok\b", r"\bvâng\b", r"\bừ\b", r"\buhm\b", r"\baha\b", r"\bờ\b", r"\bơi\b"
        ]
        self.ambiguous_keywords = [
            r"cái này", r"nó", r"vấn đề đó", r"mức này", r"đối tượng nào",
            r"bao nhiêu", r"thế nào", r"quy định gì", r"hỏi về luật",
            r"hỏi về quy định", r"quyết định này", r"văn bản này", r"thông tư này",
            r"nghị định này", r"luật này"
        ]

        # Mẫu câu training cho Centroid
        self.reference_examples = {
            Intent.NON_LEGAL: [
                "thời tiết hôm nay", "kết quả bóng đá", "công thức nấu ăn", "giá vàng",
                "hướng dẫn cài đặt windows", "mua điện thoại ở đâu",
                "tin tức thế giới", "đánh giá phim", "cách nấu cơm",
                "hôm nay ăn gì", "tư vấn mua laptop", "cách làm giàu"
            ],
            Intent.CHITCHAT: [
                "xin chào", "hello", "hi", "chào buổi sáng", "good morning",
                "bạn tên gì", "bạn là ai", "giới thiệu bản thân", "bạn có thể làm gì",
                "tạm biệt", "bye", "cảm ơn", "thank you", "thanks", "ok"
            ],
            Intent.LEGAL_EDU: [
                "điều kiện thăng hạng giáo viên", "mức lương mầm non",
                "quy định dạy thêm học thêm", "phụ cấp đứng lớp",
                "tiêu chuẩn chức danh nghề nghiệp", "miễn giảm học phí",
                "chính sách ưu đãi giáo dục", "định mức biên chế",
                "quyết định thành lập trường", "chứng chỉ hành nghề sư phạm",
                "quy định tuyển sinh lớp 10", "xét tuyển đại học",
                "phụ cấp thu hút nhà giáo", "luật giáo dục quy định gì về học bổng",
                "tiêu chuẩn hiệu trưởng trường tiểu học", "thủ tục thăng hạng viên chức giáo viên",
                "chế độ nghỉ thai sản của giáo viên", "quy định chuyển trường cho học sinh",
                "chế độ phụ cấp đặc thù ngành giáo dục", "tiêu chuẩn cơ sở vật chất trường học",
                "hướng dẫn xếp lương giáo viên trung học cơ sở", "quy định dạy học trực tuyến",
                "chính sách hỗ trợ học sinh khuyết tật", "điều kiện mở ngành đào tạo đại học",
                "quy chế đánh giá học sinh trung học", "bảo hiểm y tế học sinh sinh viên"
            ],
            Intent.AMBIGUOUS: [
                "văn bản này nói gì", "quy định ở đâu", "mức này bao nhiêu",
                "cho tôi hỏi về cái này", "vấn đề đó xử lý sao",
                "giúp tôi giải đáp thắc mắc"
            ],
            Intent.CLARIFY: [
                "bạn có thể tư vấn cho tôi được không", "giúp tôi vấn đề này với",
                "tôi cần hỏi một chút", "trợ lý ơi giúp tôi"
            ]
        }
        
        self.reference_embeddings = {}
        self._initialize_references()

    def _initialize_references(self):
        cache_path = Path(".cache/router_ref_embeddings.json")
        cache_key = hashlib.md5(
            json.dumps(
                {
                    "examples": {k.value: v for k, v in self.reference_examples.items()},
                    "vector_size": getattr(self.embedder, "vector_size", 768)
                },
                sort_keys=True
            ).encode()
        ).hexdigest()

        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if cached.get("key") == cache_key:
                    self.reference_embeddings = {
                        Intent(k): v for k, v in cached["embeddings"].items()
                    }
                    logger.info("Router reference embeddings loaded from disk cache.")
                    return
            except Exception:
                pass

        for intent, examples in self.reference_examples.items():
            self.reference_embeddings[intent] = [self.embedder.embed_query(ex) for ex in examples]

        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps({
                "key": cache_key,
                "embeddings": {k.value: v for k, v in self.reference_embeddings.items()}
            }),
            encoding="utf-8"
        )
        logger.info("Router reference embeddings computed and saved to disk cache.")

    def detect_ambiguity(self, query: str, has_context: bool = False) -> float:
        """Detect how ambiguous a query is.

        Returns:
            float 0.0-1.0 where 1.0 = very ambiguous.
        """
        query_lower = query.lower().strip()
        words = query_lower.split()
        word_count = len(words)

        # Component scores
        scores = []

        # Kiểm tra có legal keyword rõ ràng không
        has_clear_legal = any(re.search(p, query_lower) for p in self.legal_keywords)

        # 1. Short query (≤3 words) → high ambiguity
        if word_count <= 3:
            scores.append(0.5 if has_clear_legal else 0.9)
        elif word_count <= 5:
            scores.append(0.3 if has_clear_legal else 0.5)
        else:
            scores.append(0.1)

        # 2. Contains vague/ambiguous words → high ambiguity
        vague_terms = [
            "cái này", "nó", "quy định gì", "thủ tục", "vấn đề đó",
            "mức này", "đối tượng nào", "bao nhiêu", "thế nào",
            "hỏi về luật", "hỏi về quy định", "cái gì", "như thế nào",
            "ra sao", "là gì", "này"
        ]
        has_vague = any(term in query_lower for term in vague_terms)
        if has_vague:
            scores.append(0.85)
        else:
            scores.append(0.1)

        # 3. No specific entities (law name, document number, date) → high ambiguity
        has_entity = bool(re.search(
            r"(\d+/\d+/[A-ZĐ\-]+|"  # Document number: 12/2024/TT-BGDĐT
            r"điều\s+\d+|"           # Article reference: điều 5
            r"khoản\s+\d+|"          # Clause reference: khoản 2
            r"nghị định\s+\d+|"      # Decree: nghị định 123
            r"thông tư\s+\d+|"       # Circular: thông tư 45
            r"luật\s+\d+|"           # Law with number
            r"\d{4}|"                # Year
            r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",  # Date
            query_lower
        ))
        if not has_entity:
            scores.append(0.7)
        else:
            scores.append(0.1)

        # Weighted average: short_query(0.3) + vague_terms(0.4) + no_entity(0.3)
        weights = [0.3, 0.4, 0.3]
        ambiguity = sum(s * w for s, w in zip(scores, weights))
        
        # If we have previous chat/conversational context, resolve co-references and reduce ambiguity
        if has_context:
            ambiguity = ambiguity * 0.4  # Reduce ambiguity score by 60%
            
        return round(min(1.0, max(0.0, ambiguity)), 4)

    def _cosine_similarity(self, v1, v2):
        return np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2))

    def has_legal_keywords(self, query: str) -> bool:
        query_lower = query.lower()
        return any(re.search(p, query_lower) for p in self.legal_keywords)

    def detect_intent_rule_based(self, query: str) -> Optional[Intent]:
        query_lower = query.lower()
        word_count = len(query.split())
        
        # 1. Chặn câu hỏi OOS
        is_education = any(re.search(p, query_lower) for p in self.education_keywords)
        if not is_education and any(re.search(p, query_lower) for p in self.oos_keywords):
            return Intent.OUT_OF_SCOPE
            
        # 2. Nhận diện System How-to / Clarify signals
        if any(re.search(p, query_lower) for p in self.system_howto_keywords):
            return Intent.CLARIFY

        # 3. Chào hỏi / tương tác xã giao phải dừng ở router.
        # Nếu để rơi xuống rule "câu cực ngắn", "Xin chào bạn" bị route
        # thành AMBIGUOUS và kích hoạt RAG/LLM không cần thiết.
        if any(re.search(p, query_lower) for p in self.chitchat_patterns):
            return Intent.CHITCHAT

        # 3b. Follow-up queries with only a year (no doc type) → CLARIFY
        # Examples: "2019 thì sao?", "vậy còn 2020?" — missing doc context
        has_year_only = bool(re.search(r"\b(19|20)\d{2}\b", query_lower))
        has_doc_type = bool(re.search(r"\b(luật|nghị định|thông tư|quyết định|chỉ thị)\b", query_lower))
        has_followup = bool(re.search(r"\b(vậy còn|thì sao|thế nào|ra sao)\b", query_lower))
        if has_year_only and not has_doc_type and has_followup:
            return Intent.CLARIFY
            
        # 4. Check specific Legal signals (Số hiệu văn bản, Điều/Khoản cụ thể,
        #    hoặc "luật <topic> <year>")
        if re.search(r"(\d+/\d+/[A-ZĐ\-]+|điều \d+|khoản \d+|nghị định \d+|thông tư \d+)", query_lower):
            return Intent.LEGAL_EDU
        # "luật giáo dục 2016", "luật đất đai 2024", etc.
        if re.search(r"\bluật\s+\w+.*\b(19|20)\d{2}\b", query_lower):
            return Intent.LEGAL_EDU
            
        # 5. Check Broad topics -> AMBIGUOUS
        # Nếu query chứa từ khóa rộng VÀ ngắn -> AMBIGUOUS
        is_broad = any(re.search(p, query_lower) for p in self.broad_legal_keywords)
        is_vague = any(re.search(p, query_lower) for p in self.ambiguous_keywords)
        
        # Đặc biệt: "quyết định này", "thông tư này", "nghị định này", "văn bản này" không kèm số hiệu cụ thể
        has_nayi_ref = any(re.search(p, query_lower) for p in [r"quyết định này", r"thông tư này", r"nghị định này", r"văn bản này", r"luật này"])
        has_specific_ref = bool(re.search(r"(\d+/\d+|điều \d+|khoản \d+)", query_lower))
        if has_nayi_ref and not has_specific_ref:
            return Intent.AMBIGUOUS

        if (is_broad or is_vague) and word_count < 10:
            return Intent.AMBIGUOUS
            
        # 6. Check Legal keywords nghiệp vụ
        if self.has_legal_keywords(query):
            # Danh sách keyword cụ thể — rõ ràng dù query ngắn
            _specific = [
                r"học phí", r"lương", r"phụ cấp", r"thăng hạng", r"biên chế",
                r"tuyển sinh", r"học bổng", r"giáo viên", r"giảng viên",
                r"mầm non", r"tiểu học", r"trung học", r"đại học", r"nhà giáo", r"giáo dục",
                r"điều\s+\d+", r"khoản\s+\d+", r"nghị định", r"thông tư",
            ]
            is_specific = any(re.search(p, query_lower) for p in _specific)

            if is_specific:
                return Intent.LEGAL_EDU      # rõ ràng dù ngắn
            if word_count >= 4:
                return Intent.LEGAL_EDU      # đủ dài + có legal keyword
            return Intent.AMBIGUOUS          # ngắn + không rõ
            
        # 7. Default cho câu cực ngắn
        if word_count < 4:
            return Intent.AMBIGUOUS
            
        return None

    def route(self, query: str, has_context: bool = False) -> Tuple[Intent, float, float]:
        """Route query to intent with confidence and ambiguity scores.

        Returns:
            Tuple[Intent, float, float]: (intent, confidence, ambiguity)
                - confidence: 0.0-1.0, how confident we are in the classification
                - ambiguity: 0.0-1.0, how ambiguous the query is (1.0 = very ambiguous)
        """
        query_lower = query.lower()
        ambiguity = self.detect_ambiguity(query, has_context=has_context)

        rule_intent = self.detect_intent_rule_based(query)
        if rule_intent:
            confidence = {
                Intent.LEGAL_EDU: 0.95, Intent.NON_LEGAL: 0.90,
                Intent.CLARIFY: 0.85, Intent.AMBIGUOUS: 0.75,
            }.get(rule_intent, 0.80)
            logger.info("routing_rule", extra={"intent": rule_intent.value, "confidence": confidence, "ambiguity": round(ambiguity, 3)})
            return rule_intent, confidence, ambiguity

        query_vec = self.embedder.embed_query(query)
        results = []
        for intent, ref_vecs in self.reference_embeddings.items():
            scores = [self._cosine_similarity(query_vec, ref_vec) for ref_vec in ref_vecs]
            max_score = max(scores) if scores else 0.0
            results.append((intent, max_score))

        results.sort(key=lambda x: x[1], reverse=True)
        best_intent, best_score = results[0]

        if best_score > self.thresholds.get(best_intent, 0.65):
            logger.info("routing_semantic", extra={"intent": best_intent.value, "confidence": round(best_score, 3), "ambiguity": round(ambiguity, 3)})
            return best_intent, best_score, ambiguity

        if any(re.search(p, query_lower) for p in self.chitchat_patterns):
            logger.info("routing_chitchat", extra={"intent": Intent.CHITCHAT.value, "confidence": 0.9})
            return Intent.CHITCHAT, 0.9, ambiguity

        # Nothing is similar enough to decide: search anyway rather than block a legal
        # question; the agent prompt still refuses off-topic requests.
        logger.info("routing_uncertain", extra={"intent": Intent.AMBIGUOUS.value, "score": round(best_score, 3)})
        return Intent.AMBIGUOUS, best_score, ambiguity

_router_instance: Optional["SemanticRouter"] = None

def get_semantic_router() -> "SemanticRouter":
    """Singleton factory — trả về instance duy nhất."""
    global _router_instance
    if _router_instance is None:
        _router_instance = SemanticRouter()
    return _router_instance
