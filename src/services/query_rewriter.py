import os
import re
from typing import Optional
from openai import OpenAI, AsyncOpenAI
from src.core.logging import get_logger

logger = get_logger(component="query_rewriter")

class QueryRewriter:
    def __init__(self, model=None):
        from src.core.config import OPENAI_API_KEY, DASHSCOPE_API_KEY, DASHSCOPE_ENDPOINT, DEFAULT_MODEL
        self.model = model or DEFAULT_MODEL
        
        if "gpt" in self.model.lower():
            self.client = OpenAI(api_key=OPENAI_API_KEY or "dummy")
            self.async_client = AsyncOpenAI(api_key=OPENAI_API_KEY or "dummy")
        else:
            self.client = OpenAI(
                api_key=DASHSCOPE_API_KEY or "dummy",
                base_url=DASHSCOPE_ENDPOINT
            )
            self.async_client = AsyncOpenAI(
                api_key=DASHSCOPE_API_KEY or "dummy",
                base_url=DASHSCOPE_ENDPOINT
            )
        
        # Dictionary đồng nghĩa pháp lý (~ROI cao)
        self.synonym_dict = {
            "thành lập": ["thành lập", "mở", "thành lập mới"],
            "kiểm định": ["kiểm định", "đánh giá chất lượng"],
            "giảng viên": ["giảng viên", "giáo viên"],
            "đào tạo": ["đào tạo", "huấn luyện", "bồi dưỡng"],
            "học phí": ["học phí", "tiền học", "kinh phí đào tạo"],
            "miễn giảm": ["miễn giảm", "ưu đãi", "chế độ chính sách"],
            "tuyển sinh": ["tuyển sinh", "xét tuyển", "nhập học"],
            "văn bằng": ["văn bằng", "bằng cấp", "chứng chỉ"],
            "biên chế": ["biên chế", "hợp đồng", "vị trí việc làm"],
            "hiệu lực": ["hiệu lực", "áp dụng", "hiện hành", "có giá trị"],
        }
        
        # Bản đồ viết tắt
        self.abbreviations = {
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

        # Filler words / polite phrases that dilute search signal
        self.filler_patterns = [
            r"\b(xin chào|hello|hi)\b",
            r"\b(vui lòng|làm ơn|please)\b",
            r"\b(cho tôi hỏi|cho mình hỏi|cho biết|cho em hỏi)\b",
            r"\b(tôi muốn hỏi|em muốn hỏi|mình muốn hỏi)\b",
            r"\b(bạn có thể|anh có thể|chị có thể)\b",
            r"\b(tư vấn giúp|giúp tôi|giúp mình|giúp em)\b",
            r"\b(theo quy định|theo luật|căn cứ theo)\b",
            r"\b(hiện nay|hiện tại|hiện hành)\b",
            r"\b(được quy định như thế nào|như thế nào|ra sao)\b",
            r"\b(có những gì|là gì|là bao nhiêu|có bao nhiêu)\b",
        ]

    def normalize_query(self, query: str) -> str:
        """Chuẩn hóa query: lowercase, khử dấu câu, xử lý viết tắt, loại bỏ filler words."""
        q = query.lower()
        
        # 0. Strip filler words (polite phrases, filler questions)
        for pattern in self.filler_patterns:
            q = re.sub(pattern, " ", q)
        q = re.sub(r"\s+", " ", q).strip()
        
        # 1. Khử dấu câu dư thừa (giữ lại dấu / cho số hiệu văn bản)
        q = re.sub(r"[^\w\s/]", " ", q)
        q = re.sub(r"\s+", " ", q).strip()
        
        # 2. Chuẩn hóa viết tắt
        for pattern, replacement in self.abbreviations.items():
            q = re.sub(pattern, replacement, q)
            
        # 3. Chuẩn hóa số (điều 05 -> điều 5)
        q = re.sub(r"\bđiều 0(\d)\b", r"điều \1", q)
        q = re.sub(r"\bkhoản 0(\d)\b", r"khoản \1", q)
        
        return q

    def expand_keywords(self, query: str) -> str:
        """Tăng recall bằng cách thêm từ đồng nghĩa từ dictionary (BM25 focus)."""
        words = query.split()
        expanded = []
        used = set()
        for w in words:
            used.add(w.lower())

        # Check single words
        for w in words:
            expanded.append(w)
            if w in self.synonym_dict:
                for syn in self.synonym_dict[w]:
                    if syn not in used:
                        expanded.append(syn)
                        used.add(syn)

        # Check multi-word phrases
        q_lower = query.lower()
        for phrase, syns in self.synonym_dict.items():
            if ' ' in phrase and phrase in q_lower:
                for syn in syns:
                    if syn not in used:
                        expanded.append(syn)
                        used.add(syn)

        return " ".join(expanded)

    def generate_paraphrases(self, query: str, n: int = 2) -> list[str]:
        """Tạo các biến thể paraphrase ngắn gọn (thay thế HyDE nặng nề)."""
        prompt = f"""Viết {n} cách diễn đạt khác ngắn gọn của câu hỏi sau, giữ nguyên ý nghĩa pháp lý.
Yêu cầu: Không quá 15 từ, không giải thích.
Câu hỏi: "{query}"
Kết quả:"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=100
            )
            lines = response.choices[0].message.content.strip().split("\n")
            # Làm sạch kết quả (bỏ số thứ tự nếu có)
            paraphrases = [re.sub(r"^\d+\.\s*", "", line).strip() for line in lines if line.strip()]
            return paraphrases[:n]
        except Exception as e:
            logger.error("paraphrase_error", error=str(e))
            return []

    def rewrite_for_hyde(self, query: str) -> str:
        """
        Triển khai HyDE chuyên biệt cho Luật Giáo dục Việt Nam.
        """
        prompt = f"""Bạn là một chuyên gia soạn thảo văn bản quy phạm pháp luật tại Bộ Giáo dục và Đào tạo Việt Nam.
Dựa trên câu hỏi, hãy viết một ĐOẠN TRÍCH giả định từ một Thông tư hoặc Nghị định (khoảng 2-3 câu) trả lời trực tiếp vấn đề này.
Yêu cầu: 
- Sử dụng ngôn ngữ hành chính: "Quy định về...", "Đối tượng áp dụng...", "Mức chi...", "Điều kiện...".
- Tập trung vào các thực thể: giáo viên, học sinh, cơ sở giáo dục, học phí, bằng cấp.
- Không dẫn giải, chỉ viết nội dung quy định.

Câu hỏi: {query}

Đoạn văn bản luật giả định:"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=200
            )
            hyde_query = response.choices[0].message.content.strip()
            logger.debug("hyde_generated", original=query, hyde=hyde_query)
            return hyde_query
        except Exception as e:
            logger.error("hyde_error", error=str(e))
            return query

    def expand_query(self, query: str) -> str:
        """Làm giàu query bằng cách thêm các từ đồng nghĩa pháp lý."""
        prompt = f"""Hãy làm giàu câu hỏi sau bằng cách thêm các từ đồng nghĩa hoặc thuật ngữ pháp lý liên quan để cải thiện kết quả tìm kiếm. 
Chỉ trả về chuỗi văn bản đã được làm giàu, không giải thích thêm.

Câu hỏi: {query}
Kết quả:"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=100
            )
            expanded = response.choices[0].message.content.strip()
            return f"{query} {expanded}"
        except Exception as e:
            logger.error("expansion_error", error=str(e))
            return query
    def extract_prf_keywords(self, query: str, context: str) -> str:
        """Lấy keyword từ context (Top docs) để search lại (PRF)."""
        # Khử stopword đơn giản bằng regex (lấy các từ có độ dài từ 4-15 ký tự)
        # Loại bỏ các số thuần túy
        words = re.findall(r"\b[a-zđàáảãạèéẻẽẹìíỉĩịòóỏõọùúủũụỳýỷỹỵ]{4,15}\b", context.lower())
        prf_keywords = list(dict.fromkeys(words))[:8] # Lấy Top 8 từ mới
        return query + " " + " ".join(prf_keywords)

    async def generate_paraphrases_async(self, query: str, n: int = 2) -> list[str]:
        """Bản async của generate_paraphrases."""
        prompt = f"""Viết {n} cách diễn đạt khác ngắn gọn của câu hỏi sau, giữ nguyên ý nghĩa pháp lý.
Yêu cầu: Không quá 15 từ, không giải thích.
Câu hỏi: "{query}"
Kết quả:"""
        try:
            response = await self.async_client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=100
            )
            lines = response.choices[0].message.content.strip().split("\n")
            paraphrases = [re.sub(r"^\d+\.\s*", "", line).strip() for line in lines if line.strip()]
            return paraphrases[:n]
        except Exception as e:
            logger.error("paraphrase_async_error", error=str(e))
            return []
