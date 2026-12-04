"""
Vietnamese Legal Domain Custom Prompts for RAGAS Metrics.

Provides domain-specific prompt examples for evaluating RAG pipelines
against Vietnamese legal documents (Luật, Nghị định, Thông tư, etc.).

Based on RAGAS v0.4.x customization API:
- Faithfulness: Custom NLIStatementPrompt with legal context examples
- DiscreteMetric: LLM-based citation evaluation
"""

from ragas.metrics import DiscreteMetric
from ragas.metrics._faithfulness import NLIStatementInput, NLIStatementOutput, NLIStatementPrompt


# ---------------------------------------------------------------------------
# Faithfulness Custom Prompt — Vietnamese Legal Domain
# ---------------------------------------------------------------------------

class VietnameseLegalFaithfulnessPrompt(NLIStatementPrompt):
    """Custom faithfulness prompt with Vietnamese legal domain examples.

    Teaches the LLM judge to:
    - Evaluate claims against Vietnamese legal context
    - Recognize legal terminology (Điều, Khoản, Điểm, Nghị định, Luật)
    - Reject hallucinated legal references
    """

    instruction = """Nhiệm vụ của bạn là đánh giá độ trung thực của các câu phát biểu dựa trên ngữ cảnh pháp lý đã cho. 
Với mỗi câu phát biểu, hãy trả về verdict là 1 nếu câu đó có thể được suy ra trực tiếp từ ngữ cảnh, hoặc 0 nếu không thể.
Ngữ cảnh là các văn bản pháp luật Việt Nam (Luật, Nghị định, Thông tư). Hãy chú ý đến các trích dẫn Điều, Khoản, Điểm."""

    examples = [
        (
            NLIStatementInput(
                context="Điều 76 Luật Giáo dục số 43/2019/QH14 quy định về quyền của người học, bao gồm: a) Được học tập, nghiên cứu; b) Được tôn trọng và đối xử bình đẳng; c) Được hưởng chính sách ưu tiên.",
                statements=[
                    "Người học có quyền được học tập và nghiên cứu.",
                    "Người học có quyền được học miễn phí.",
                    "Người học có quyền được tôn trọng và đối xử bình đẳng.",
                ],
            ),
            NLIStatementOutput(
                statements=[
                    {"statement": "Người học có quyền được học tập và nghiên cứu.", "reason": "Context xác nhận 'Được học tập, nghiên cứu' tại điểm a).", "verdict": 1},
                    {"statement": "Người học có quyền được học miễn phí.", "reason": "Context không đề cập đến 'học miễn phí'. Đây là thông tin không có trong ngữ cảnh.", "verdict": 0},
                    {"statement": "Người học có quyền được tôn trọng và đối xử bình đẳng.", "reason": "Context xác nhận 'Được tôn trọng và đối xử bình đẳng' tại điểm b).", "verdict": 1},
                ]
            ),
        ),
        (
            NLIStatementInput(
                context="Điều 5 Luật Giáo dục 2019: Hệ thống giáo dục quốc dân gồm giáo dục mầm non, giáo dục phổ thông, giáo dục nghề nghiệp, giáo dục đại học.",
                statements=[
                    "Hệ thống giáo dục quốc dân gồm 4 cấp học.",
                    "Hệ thống giáo dục quốc dân gồm giáo dục mầm non, giáo dục phổ thông, giáo dục nghề nghiệp, giáo dục đại học.",
                    "Hệ thống giáo dục quốc dân bao gồm cả sau đại học.",
                ],
            ),
            NLIStatementOutput(
                statements=[
                    {"statement": "Hệ thống giáo dục quốc dân gồm 4 cấp học.", "reason": "Context liệt kê đúng 4 cấp: mầm non, phổ thông, nghề nghiệp, đại học.", "verdict": 1},
                    {"statement": "Hệ thống giáo dục quốc dân gồm giáo dục mầm non, giáo dục phổ thông, giáo dục nghề nghiệp, giáo dục đại học.", "reason": "Context xác nhận đúng 4 cấp học này.", "verdict": 1},
                    {"statement": "Hệ thống giáo dục quốc dân bao gồm cả sau đại học.", "reason": "Context không đề cập 'sau đại học'. Đây là thông tin hallucinated.", "verdict": 0},
                ]
            ),
        ),
        (
            NLIStatementInput(
                context="Nghị định 81/2021/NĐ-CP quy định mức học phí tối đa đối với cơ sở giáo dục đại học công lập: nhóm I tối đa 1.500.000 đồng/sinh viên/tháng.",
                statements=[
                    "Học phí đại học công lập tối đa 1.500.000 đồng/tháng.",
                    "Học phí đại học công lập miễn phí.",
                ],
            ),
            NLIStatementOutput(
                statements=[
                    {"statement": "Học phí đại học công lập tối đa 1.500.000 đồng/tháng.", "reason": "Context xác nhận mức tối đa 1.500.000 đồng/sinh viên/tháng cho nhóm I.", "verdict": 1},
                    {"statement": "Học phí đại học công lập miễn phí.", "reason": "Context nêu rõ có học phí tối đa 1.500.000 đồng, không phải miễn phí.", "verdict": 0},
                ]
            ),
        ),
    ]


# ---------------------------------------------------------------------------
# Citation Custom Metric — Vietnamese Legal Domain
# ---------------------------------------------------------------------------

def create_citation_metric():
    """Create a DiscreteMetric for evaluating legal citation quality.

    Evaluates whether the response:
    1. Cites specific legal documents (Luật, Nghị định, Thông tư)
    2. References specific articles (Điều, Khoản, Điểm)
    3. Uses correct citation format
    4. Citations match the retrieved contexts

    Note: llm is passed at scoring time via ascore(llm=..., ...)
    """
    return DiscreteMetric(
        name="citation",
        allowed_values=["0.0", "1.0"],
        prompt="""Đánh giá chất lượng trích dẫn pháp lý trong câu trả lời.

Tiêu chí:
- Trích dẫn văn bản pháp luật cụ thể (Luật, Nghị định, Thông tư, Quyết định)
- Tham chiếu Điều, Khoản, Điểm cụ thể
- Định dạng trích dẫn đúng (ví dụ: "Điều 76 Luật Giáo dục 2019", "Nghị định 81/2021/NĐ-CP")
- Trích dẫn khớp với ngữ cảnh được cung cấp

Trả về "1.0" nếu có ít nhất 1 trích dẫn pháp lý chính xác và khớp với context.
Trả về "0.0" nếu không có trích dẫn hoặc trích dẫn sai/không khớp.

Context: {retrieved_contexts}

Response: {response}""",
    )
