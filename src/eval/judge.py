import json
import logging
from openai import OpenAI
from src.eval.schemas import EvalResult, TestCase
from src.core.config import OPENAI_API_KEY

logger = logging.getLogger(__name__)

class AIJudge:
    def __init__(self, model="gpt-4o-mini"):
        if not OPENAI_API_KEY:
            logger.error("OPENAI_API_KEY is not set in environment or config.")
            raise ValueError("OPENAI_API_KEY must be configured for AIJudge.")
        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = model

    def evaluate(self, test_case: TestCase, actual_response: str) -> EvalResult:
        supporting_excerpt = test_case.supporting_excerpt or "N/A"
        chunk_breadcrumb = test_case.chunk_breadcrumb or "N/A"
        chunk_hash = test_case.chunk_hash or "N/A"
        prompt = f"""Bạn là một chuyên gia pháp luật và chuyên gia đánh giá hệ thống RAG (Retrieval-Augmented Generation).
Hãy đánh giá câu trả lời của AI Agent dựa trên các tiêu chí sau (Thang điểm 1-10):

1. **Faithfulness**: Câu trả lời có đúng với nội dung văn bản pháp luật cung cấp không? Có bịa đặt thêm thông tin không?
2. **Relevance**: Câu trả lời có giải quyết đúng vấn đề người dùng hỏi không? Có đi thẳng vào trọng tâm không?
3. **Citation**: Câu trả lời có trích dẫn đúng nguồn (Tên văn bản, Điều, Khoản) không? 
   QUY TẮC CITE: Phải có định dạng [Tên văn bản] > [Điều/Khoản].

DỮ LIỆU ĐÁNH GIÁ:
- Câu hỏi: {test_case.question}
- Đáp án mong đợi: {test_case.expected_answer}
- Trích dẫn hỗ trợ: {supporting_excerpt}
- Breadcrumb chunk: {chunk_breadcrumb}
- Chunk hash: {chunk_hash}
- Câu trả lời của Agent: {actual_response}
- Tài liệu gốc tham chiếu: {test_case.reference_doc}

TRẢ VỀ ĐỊNH DẠNG JSON (chỉ JSON): 
{{
  "faithfulness": <int>,
  "relevance": <int>,
  "citation": <int>,
  "comment": "<nhận xét ngắn gọn lý do cho điểm>"
}}"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"}
            )
            score_data = json.loads(response.choices[0].message.content)
            
            return EvalResult(
                question=test_case.question,
                expected_answer=test_case.expected_answer,
                actual_response=actual_response,
                faithfulness=score_data.get("faithfulness", 0),
                relevance=score_data.get("relevance", 0),
                citation=score_data.get("citation", 0),
                judge_comment=score_data.get("comment", ""),
                metadata={
                    "reference_doc": test_case.reference_doc,
                    "expected_doc_ids": test_case.expected_doc_ids,
                    "supporting_excerpt": test_case.supporting_excerpt,
                    "chunk_breadcrumb": test_case.chunk_breadcrumb,
                    "chunk_hash": test_case.chunk_hash,
                },
            )
        except Exception as e:
            logger.error(f"Error in Judge AI: {e}")
            return EvalResult(
                question=test_case.question,
                expected_answer=test_case.expected_answer,
                actual_response=actual_response,
                faithfulness=0, relevance=0, citation=0,
                judge_comment=f"Evaluation failed: {str(e)}",
                metadata={
                    "reference_doc": test_case.reference_doc,
                    "expected_doc_ids": test_case.expected_doc_ids,
                    "supporting_excerpt": test_case.supporting_excerpt,
                    "chunk_breadcrumb": test_case.chunk_breadcrumb,
                    "chunk_hash": test_case.chunk_hash,
                },
            )
