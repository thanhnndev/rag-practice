import os
import json
import random
import sys
import hashlib
import logging
import re
import uuid
from typing import Any, Optional
from tqdm import tqdm
from openai import OpenAI

# Ensure project root is in path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../"))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.services.vector_store import QdrantStore
from src.core.config import OPENAI_API_KEY

logger = logging.getLogger(__name__)


class SyntheticTestCaseGenerator:
    def __init__(self, collection_name=None):
        self.store = QdrantStore(collection_name=collection_name)
        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = "gpt-4o-mini"
        self.max_retries = 3

    @staticmethod
    def _normalize(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip().lower()

    @staticmethod
    def _content_hash(content: str) -> str:
        digest = hashlib.md5(content.encode("utf-8")).hexdigest()
        return str(uuid.UUID(digest))

    @staticmethod
    def _extract_excerpt_from_content(content: str, excerpt: str) -> bool:
        return SyntheticTestCaseGenerator._normalize(excerpt) in SyntheticTestCaseGenerator._normalize(content)

    @staticmethod
    def _is_answer_supported(content: str, answer: str, excerpt: Optional[str] = None) -> bool:
        normalized_content = SyntheticTestCaseGenerator._normalize(content)
        normalized_answer = SyntheticTestCaseGenerator._normalize(answer)

        if normalized_answer and normalized_answer in normalized_content:
            return True

        if excerpt:
            normalized_excerpt = SyntheticTestCaseGenerator._normalize(excerpt)
            if normalized_answer and normalized_answer in normalized_excerpt:
                return True

            answer_tokens = [t for t in re.findall(r"[0-9A-Za-zÀ-ỹ]+", normalized_answer) if len(t) > 2]
            if not answer_tokens:
                return False

            overlap = sum(1 for token in answer_tokens if token in normalized_excerpt or token in normalized_content)
            return overlap / len(answer_tokens) >= 0.6

        return False

    def _build_prompt(self, content: str, title: str, breadcrumb: str) -> str:
        return f"""Dựa trên đoạn văn bản pháp luật sau, hãy tạo 1 test case cho hệ thống RAG.

CHỈ ĐƯỢC dùng thông tin có trong nội dung bên dưới. Không được suy diễn ra ngoài văn bản.
Ưu tiên chọn một fact cụ thể, rõ ràng, có thể kiểm chứng trực tiếp trong chunk.

TIÊU ĐỀ:
{title}

BREADCRUMB:
{breadcrumb}

NỘI DUNG:
\"\"\"{content}\"\"\"

YÊU CẦU:
1. question: Một câu hỏi tự nhiên mà người dùng có thể hỏi, và câu trả lời phải nằm trực tiếp trong nội dung.
2. expected_answer: Câu trả lời ngắn gọn, chính xác, chỉ dùng dữ liệu trong nội dung.
3. supporting_excerpt: Trích nguyên văn 1 đến 2 câu hoặc một cụm câu ngắn từ NỘI DUNG làm bằng chứng.

RÀNG BUỘC:
- supporting_excerpt phải là nguyên văn từ NỘI DUNG.
- expected_answer phải được chứng minh bởi supporting_excerpt.
- Nếu chunk quá mơ hồ hoặc không có fact rõ ràng, trả về {{ "skip": true, "reason": "..." }}.

TRẢ VỀ JSON:
{{
  "question": "...",
  "expected_answer": "...",
  "supporting_excerpt": "...",
  "skip": false
}}"""

    def get_random_chunks(self, limit=50):
        """Lấy ngẫu nhiên các chunks từ Qdrant"""
        logger.info("Fetching chunks from Qdrant", extra={"limit": limit})

        pool_target = max(limit * 8, 100)
        batch_size = min(max(limit * 2, 50), 250)
        collected = []
        offset = None

        while len(collected) < pool_target:
            points, offset = self.store.client.scroll(
                collection_name=self.store.collection_name,
                limit=batch_size,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )

            if not points:
                break

            collected.extend(points)

            if offset is None:
                break

        if not collected:
            logger.warning("No chunks found in Qdrant")
            return []

        eligible = []
        for point in collected:
            payload = getattr(point, "payload", {}) or {}
            content = str(payload.get("content", "")).strip()
            title = str(payload.get("title", "")).strip()
            if len(content) >= 120 and title:
                eligible.append(point)

        if not eligible:
            eligible = collected

        sample_size = min(len(eligible), limit)
        return random.sample(eligible, sample_size)

    def generate_case(self, chunk):
        chunk_payload = chunk.payload
        content = chunk_payload.get("content", "")
        title = chunk_payload.get("title", "Văn bản không tên")
        doc_id = str(chunk.id)
        breadcrumb = chunk_payload.get("metadata", {}).get("breadcrumb", title)
        content_hash = self._content_hash(content)

        prompt = self._build_prompt(content=content, title=title, breadcrumb=breadcrumb)

        last_error: Optional[str] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"},
                    temperature=0,
                )
                data: dict[str, Any] = json.loads(response.choices[0].message.content)

                if data.get("skip"):
                    logger.info(
                        "Skipping chunk flagged by generator",
                        extra={"title": title, "reason": data.get("reason", ""), "attempt": attempt},
                    )
                    return None

                question = str(data.get("question", "")).strip()
                expected_answer = str(data.get("expected_answer", "")).strip()
                supporting_excerpt = str(data.get("supporting_excerpt", "")).strip()

                if not question or not expected_answer or not supporting_excerpt:
                    raise ValueError("Missing required fields in generated JSON")

                if not self._extract_excerpt_from_content(content, supporting_excerpt):
                    raise ValueError("supporting_excerpt is not an exact excerpt from chunk content")

                if not self._is_answer_supported(content, expected_answer, supporting_excerpt):
                    raise ValueError("expected_answer is not sufficiently supported by chunk content")

                return {
                    "question": question,
                    "expected_answer": expected_answer,
                    "reference_doc": title,
                    "expected_doc_ids": [doc_id],
                    "supporting_excerpt": supporting_excerpt,
                    "chunk_breadcrumb": breadcrumb,
                    "chunk_hash": content_hash,
                }
            except Exception as e:
                last_error = str(e)
                logger.warning(
                    "Failed to generate grounded case, retrying",
                    extra={"title": title, "attempt": attempt, "error": last_error},
                )

        logger.error("Unable to generate valid case after retries", extra={"title": title, "error": last_error})
        return None

    def run(self, count=50, output_path="data/eval/synthetic_test_cases.json"):
        chunks = self.get_random_chunks(limit=max(count, 50))
        test_cases = []
        
        logger.info("Generating synthetic test cases", extra={"candidate_chunks": len(chunks), "target": count})
        for chunk in tqdm(chunks, desc="Generating test cases"):
            case = self.generate_case(chunk)
            if case:
                test_cases.append(case)
            if len(test_cases) >= count:
                break
        
        # Tạo thư mục nếu chưa có
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(test_cases, f, ensure_ascii=False, indent=2)

        logger.info("Synthetic test cases written", extra={"count": len(test_cases), "path": output_path})

if __name__ == "__main__":
    generator = SyntheticTestCaseGenerator()
    generator.run(count=50)
