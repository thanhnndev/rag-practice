import re
import logging
from typing import Dict, Any, List, Optional
from enum import Enum
from qdrant_client import models

logger = logging.getLogger(__name__)

class GateState(Enum):
    PASS = "PASS"   # Đủ rõ để áp filter cứng
    SOFT = "SOFT"   # Có tín hiệu nhưng chưa chắc, nên dùng lọc nhẹ hoặc bias
    SKIP = "SKIP"   # Không có tín hiệu metadata

class QueryFilterExtractor:
    """Bóc tách metadata từ query bằng Rule-based (Regex & Keywords)"""
    
    def __init__(self):
        # Danh sách các loại văn bản phổ biến và viết tắt
        self.doc_types = {
            "thông tư": "Thông tư",
            "tt": "Thông tư",
            "nghị định": "Nghị định",
            "nđ": "Nghị định",
            "quyết định": "Quyết định",
            "qđ": "Quyết định",
            "nghị quyết": "Nghị quyết",
            "nq": "Nghị quyết",
            "luật": "Luật",
            "pháp lệnh": "Pháp lệnh",
            "pl": "Pháp lệnh",
            "chỉ thị": "Chỉ thị",
            "ct": "Chỉ thị"
        }
        
        # Danh sách địa phương (mở rộng)
        self.provinces = [
            "Hà Nội", "Hồ Chí Minh", "TP.HCM", "TPHCM", "Sài Gòn",
            "Đà Nẵng", "Hải Phòng", "Cần Thơ", "An Giang", "Bà Rịa - Vũng Tàu",
            "Bắc Giang", "Bắc Kạn", "Bạc Liêu", "Bắc Ninh", "Bến Tre",
            "Bình Định", "Bình Dương", "Bình Phước", "Bình Thuận", "Cà Mau",
            "Cao Bằng", "Đắk Lắk", "Đắk Nông", "Điện Biên", "Đồng Nai",
            "Đồng Tháp", "Gia Lai", "Hà Giang", "Hà Nam", "Hà Tĩnh",
            "Hải Dương", "Hậu Giang", "Hòa Bình", "Hưng Yên", "Khánh Hòa",
            "Kiên Giang", "Kon Tum", "Lai Châu", "Lâm Đồng", "Lạng Sơn",
            "Lào Cai", "Long An", "Nam Định", "Nghệ An", "Ninh Bình",
            "Ninh Thuận", "Phú Thọ", "Quảng Bình", "Quảng Nam", "Quảng Ngãi",
            "Quảng Ninh", "Quảng Trị", "Sóc Trăng", "Sơn La", "Tây Ninh",
            "Thái Bình", "Thái Nguyên", "Thanh Hóa", "Thừa Thiên Huế", "Tiền Giang",
            "Trà Vinh", "Tuyên Quang", "Vĩnh Long", "Vĩnh Phúc", "Yên Bái"
        ]
        
        # Regex cho năm (19xx hoặc 20xx)
        self.year_pattern = re.compile(r"\b(19|20)\d{2}\b")
        
        # Regex cho số hiệu văn bản
        self.doc_id_pattern = re.compile(r"\d+/\d+/[A-ZĐ\-]+", re.IGNORECASE)

    def extract(self, query: str) -> Dict[str, Any]:
        normalized_query = query.lower()
        results = {
            "year": None,
            "doc_type": None,
            "scope": None,
            "doc_id": None,
            "status": None
        }
        
        # 1. Extract Year
        year_match = self.year_pattern.search(query)
        if year_match:
            results["year"] = int(year_match.group())
            if results["year"] < 1900 or results["year"] > 2026:
                logger.warning("unreasonable_year", extra={"year": results["year"], "query": query[:100]})
                results["year"] = None
            
        # 2. Extract Doc Type
        for key, val in self.doc_types.items():
            if key in normalized_query:
                results["doc_type"] = val
                break
                
        # 3. Extract Scope (Province)
        query_no_dash = normalized_query.replace(" - ", " ").replace("-", " ").replace("_", " ")
        for province in self.provinces:
            prov_norm = province.lower().replace(" - ", " ").replace("-", " ").replace("_", " ")
            if prov_norm in query_no_dash or province.lower() in normalized_query:
                results["scope"] = province
                break
                
        # 4. Extract Doc ID
        id_match = self.doc_id_pattern.search(query)
        if id_match:
            results["doc_id"] = id_match.group()
            
        # 5. Extract Status
        if any(kw in normalized_query for kw in ["hết hiệu lực", "bị bãi bỏ", "hết hạn"]):
            results["status"] = "Hết hiệu lực"
        elif any(kw in normalized_query for kw in ["còn hiệu lực", "có hiệu lực", "đang áp dụng", "hiện hành"]):
            results["status"] = "Còn hiệu lực"

        extracted = {k: v for k, v in results.items() if v is not None}
        if extracted:
            logger.info("metadata_extracted", extra=extracted)

        return results

class QueryFilterGate:
    """Quyết định xem có nên áp filter cứng hay không"""
    
    # Strong signals that warrant hard filtering (PASS)
    STRONG_FIELDS = {"scope", "doc_type", "doc_id"}

    def decide(self, extracted_fields: Dict[str, Any]) -> GateState:
        signals = {k: v for k, v in extracted_fields.items() if v is not None}
        if not signals:
            return GateState.SKIP

        # PASS: at least one strong signal (scope, doc_type, doc_id)
        strong_present = self.STRONG_FIELDS & signals.keys()
        if strong_present:
            return GateState.PASS

        # SOFT: only weak signals (status) — boost, don't filter
        return GateState.SOFT

class QdrantFilterBuilder:
    """Chuyển đổi metadata đã bóc tách sang Qdrant Filter.
    
    MatchValue works on non-indexed payload fields via linear scan,
    so no index is required. Only MatchText needs a fulltext index.
    """
    
    @staticmethod
    def _scope_variants(name: str) -> list:
        """Generate scope variants matching DB format (e.g. 'Tỉnh Bà Rịa-Vũng Tàu')."""
        # Normalize: " - " separator → "-", keep other spaces
        normalized = re.sub(r"\s*-\s*", "-", name).strip()
        # Also try with space around hyphen
        spaced = normalized.replace("-", " - ")

        variants = {normalized, spaced}

        # Detect if this is a multi-part name (contains hyphen separator)
        has_hyphen = "-" in normalized

        special_cities = {
            "Hà Nội", "Hồ Chí Minh", "TP.HCM", "TPHCM", "Sài Gòn",
            "Đà Nẵng", "Hải Phòng", "Cần Thơ",
        }

        is_special_city = normalized in special_cities or any(
            s.lower() in name.lower() for s in special_cities
        )

        if is_special_city:
            for v in list(variants):
                variants.add(f"Thành Phố {v}")
                variants.add(f"Thành phố {v}")
            name_lower = name.lower()
            if "hồ chí" in name_lower:
                variants.add("Thành Phố Hồ Chí Minh")
                variants.add("TP.HCM")
                variants.add("TPHCM")
        else:
            for v in list(variants):
                variants.add(f"Tỉnh {v}")

        # Also try "Trên Toàn Tỉnh {name}" pattern (without prefix)
        for v in list(variants):
            clean = re.sub(r"^(Tỉnh|Thành Phố|Thành phố)\s+", "", v)
            if clean != v:
                variants.add(f"Trên Toàn Tỉnh {clean}")

        return [v for v in variants if v]

    def build(self, fields: Dict[str, Any], soft: bool = False) -> Optional[models.Filter]:
        must_conditions = []
        should_conditions = []

        # Doc type filter: match exact doc_type
        doc_type = fields.get("doc_type")
        if doc_type:
            must_conditions.append(
                models.FieldCondition(
                    key="doc_type",
                    match=models.MatchValue(value=doc_type),
                )
            )

        # Scope / Province filter:
        # soft=True → should (scoring boost, không lọc) — cho phép văn bản quốc gia vẫn xuất hiện
        # soft=False → must (lọc cứng)
        scope = fields.get("scope")
        if scope:
            variants = self._scope_variants(scope)
            cond = models.FieldCondition(
                key="scope",
                match=models.MatchAny(any=variants),
            )
            if soft:
                should_conditions.append(cond)
            else:
                must_conditions.append(cond)

        # Status filter
        status = fields.get("status")
        if status:
            must_conditions.append(
                models.FieldCondition(
                    key="status",
                    match=models.MatchValue(value=status),
                )
            )

        # Year filter: disabled — Qdrant payload has no separate `year` field,
        # and MatchText on `issue_date` (DD/MM/YYYY) requires a fulltext index
        # that doesn't exist. Using it as `must` kills all Qdrant results silently.
        # Year matching works through BM25 on content text instead.
        # TODO: add a `year` integer field to Qdrant payload during ingestion,
        # then re-enable: match=models.MatchValue(value=year) on key="year".

        # Doc ID filter: match doc_number exactly
        doc_id = fields.get("doc_id")
        if doc_id:
            must_conditions.append(
                models.FieldCondition(
                    key="doc_number",
                    match=models.MatchValue(value=doc_id),
                )
            )

        if not must_conditions and not should_conditions:
            return None

        return models.Filter(
            must=must_conditions if must_conditions else None,
            should=should_conditions if should_conditions else None,
        )
