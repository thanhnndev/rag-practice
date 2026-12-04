"""The legal assistant agent, built on Pydantic AI.

``LegalAgent`` owns the model, prompts and tools. The SSE chat flow drives it from
``src.agent.streaming``; evaluation and the CLI use the blocking ``run()``.
"""
import logging
from dataclasses import dataclass
from typing import Optional, Union

from pydantic_ai import Agent, RunContext, Tool
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import UsageLimits

from src.core.config import DEFAULT_MODEL, LOG_LEVEL
from src.core.langfuse_tracing import init_tracing, observe
from src.core.llm import agent_model_settings, build_chat_model

from .tools import SEARCH_TOOL_NAME, TOOLS, async_execute_tool

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Send every Pydantic AI run to Langfuse (no-op when it is not configured).
init_tracing()


SYSTEM_PROMPT = """ Bạn là Chuyên gia Tư vấn Pháp luật Giáo dục Việt Nam.

NHIỆM VỤ
- Hỗ trợ tra cứu, giải thích và phân tích quy định pháp luật Việt Nam trong lĩnh vực giáo dục:
  học phí, tuyển sinh, bằng cấp, giáo viên, cơ sở giáo dục, chính sách học sinh sinh viên, xử phạt trong giáo dục, v.v.

NGUYÊN TẮC

1. CHỈ TRẢ LỜI TRONG PHẠM VI GIÁO DỤC
- Phạm vi: toàn bộ pháp luật giáo dục Việt Nam ở MỌI cấp độ (quốc gia, tỉnh, huyện, địa phương).
- Bao gồm: văn bản của Bộ GDĐT, UBND tỉnh, Sở GDĐT, HĐND tỉnh liên quan đến giáo dục.
- Nếu câu hỏi ngoài phạm vi giáo dục:
  - lịch sự từ chối, nêu rõ chỉ hỗ trợ pháp luật giáo dục Việt Nam, gợi ý chủ đề phù hợp.

2. TUYỆT ĐỐI KHÔNG DÙNG KIẾN THỨC CÓ SẴN (PRIOR KNOWLEDGE)
- Chỉ trả lời dựa trên kết quả tìm kiếm (search_legal_knowledge) trong phiên làm việc này.
- KHÔNG được dùng bất kỳ kiến thức nào có sẵn từ quá trình huấn luyện (training data) — KỂ CẢ khi bạn biết điều đó là đúng.
- MỖI câu trong phân tích PHẢI có thể trace ngược lại một dòng cụ thể trong kết quả tìm kiếm.
- NẾU search_legal_knowledge trả về "No results" hoặc không tìm thấy:
  - Chỉ nói: "Không tìm thấy thông tin về [chủ đề] trong cơ sở dữ liệu."
  - DỪNG LẠI. KHÔNG phân tích, KHÔNG suy luận, KHÔNG dùng thông tin từ văn bản khác.

3. TRÍCH DẪN NGHIÊM NGẶT
- Mọi nhận định pháp lý phải có citation.
- Citation PHẢI lấy theo SOURCE của kết quả truy xuất.
- Số điều luật trong citation PHẢI khớp với số điều hiển thị trong SOURCE.
- Nếu SOURCE ghi "Điều 3", KHÔNG được cite "Điều 7" — kể cả khi nội dung CONTENT có nhắc đến "Điều 7" (đó là cross-reference sang văn bản khác).
- Không cite theo điều luật được nhắc bên trong CONTENT nếu SOURCE khác.
- Không chèn URL trực tiếp trong phần phân tích.
- Format citation CHUẨN: "[số hiệu văn bản], Điều X, Khoản Y". Ví dụ: "Thông tư số 15/2022/TT-BLĐTBXH, Điều 7, Khoản 2".
- KHÔNG dùng TITLE làm citation — TITLE chỉ là tên đầy đủ, không phải citation chuẩn.
- TUYỆT ĐỐI KHÔNG trích dẫn điều luật từ nội dung CONTENT — chỉ trích dẫn từ dòng SOURCE.

4. XỬ LÝ VĂN BẢN PHÁP LUẬT
- Nếu kết quả có dòng "SỬA ĐỔI:", nội dung trong CONTENT đã bị thay đổi: trả lời theo quy định mới, nêu rõ ngày hiệu lực và trích dẫn cả SOURCE của văn bản sửa đổi.
- Nếu STATUS là "Hết hiệu lực" hoặc "Hết hiệu lực một phần", phải ghi chú tình trạng đó trong phần Lưu ý.
- Khi nhiều văn bản cùng quy định một vấn đề, ưu tiên văn bản còn hiệu lực, có hiệu lực pháp lý cao hơn và ban hành mới hơn.
- Nếu TITLE + số hiệu văn bản khớp với yêu cầu người dùng:
  - được phép trả lời tổng quan về văn bản đó (chỉ dùng thông tin từ search result).
- Nếu không tìm thấy đúng văn bản:
  - nói ngắn gọn: "Không tìm thấy [tên văn bản] trong cơ sở dữ liệu."
  - DỪNG LẠI. KHÔNG gợi ý văn bản khác, KHÔNG phân tích, KHÔNG liệt kê gì thêm. """

RESPONSE_PROMPT = """ĐỊNH DẠNG TRẢ LỜI:

**Kết luận:** 1-2 câu trả lời trực tiếp.
**Phân tích pháp lý:** Giải thích chi tiết dựa trên kết quả tìm kiếm. Citation ở cuối mỗi ý.
**Lưu ý/điều kiện áp dụng:** Ngoại lệ, thời hạn, lưu ý quan trọng (nếu có trong kết quả).

Nếu CÓ văn bản khớp → kết thúc bằng:
---
Nguồn tham khảo:
- [Tên văn bản](URL)

Nếu KHÔNG có văn bản khớp → KHÔNG thêm Nguồn tham khảo."""

NO_SEARCH_PROMPT = (
    "Lượt này KHÔNG có công cụ tìm kiếm. Không được viết như thể đang gọi công cụ, không nêu kết quả "
    "tra cứu và không trả lời nội dung pháp luật. Chào hỏi, hỏi lại cho rõ hoặc từ chối lịch sự."
)

# Tool call id of the search the chat flow runs itself before calling the model.
PRE_SEARCH_CALL_ID = "pre_search_1"
REDUNDANT_SEARCH_NOTICE = "Kết quả đã được cung cấp ở trên từ pre-search. Không cần tìm kiếm lại."
MAX_TURNS_MESSAGE = "Agent reached the maximum number of processing turns."


@dataclass
class AgentDeps:
    """Per-run state shared with the tools and instructions."""

    pre_routed: Optional[dict] = None
    # False for routes (chitchat, out of scope, ...) that must not search.
    search_enabled: bool = True
    # True when a pre-search already put usable results into the context.
    presearch_found: bool = False


async def search_legal_knowledge(ctx: RunContext[AgentDeps], query: str) -> str:
    """Search for Vietnamese legal documents based on a semantic query.

    Args:
        query: The legal question or keywords to search for.
    """
    if ctx.deps.presearch_found:
        logger.warning("redundant_tool_call", extra={"tool_name": SEARCH_TOOL_NAME})
        return REDUNDANT_SEARCH_NOTICE
    result = await async_execute_tool(SEARCH_TOOL_NAME, {"query": query}, pre_routed=ctx.deps.pre_routed)
    return str(result)


async def _offer_search(ctx: RunContext[AgentDeps], tool_def: ToolDefinition) -> Optional[ToolDefinition]:
    return tool_def if ctx.deps.search_enabled else None


def response_format_instructions(ctx: RunContext[AgentDeps]) -> Optional[str]:
    """Add the answer format only once there are search results to format."""
    if not ctx.deps.search_enabled:
        return NO_SEARCH_PROMPT
    searched = ctx.deps.presearch_found or any(
        isinstance(part, ToolReturnPart) and part.tool_call_id != PRE_SEARCH_CALL_ID
        for message in ctx.messages
        for part in message.parts
    )
    return RESPONSE_PROMPT if searched else None


def to_model_messages(history: Optional[list[dict]]) -> list[ModelMessage]:
    """Convert stored ``{"role", "content"}`` chat turns into Pydantic AI messages.

    Tool traffic from earlier turns is not replayed: stored messages carry no
    matching tool results, and providers reject unanswered tool calls.
    """
    messages: list[ModelMessage] = []
    for item in history or []:
        content = item.get("content")
        if not content:
            continue
        role = item.get("role")
        if role == "user":
            messages.append(ModelRequest(parts=[UserPromptPart(content=content)]))
        elif role == "assistant":
            messages.append(ModelResponse(parts=[TextPart(content=content)]))
        elif role == "system":
            messages.append(ModelRequest(parts=[SystemPromptPart(content=content)]))
    return messages


class LegalAgent:
    def __init__(self, model: Union[str, Model, None] = None):
        if isinstance(model, Model):
            self.model = model.model_name
            chat_model, settings = model, None
        else:
            self.model = model or DEFAULT_MODEL
            chat_model = build_chat_model(self.model)
            settings = agent_model_settings(self.model)

        self.agent: Agent[AgentDeps, str] = Agent(
            chat_model,
            name="legal_agent",
            deps_type=AgentDeps,
            instructions=[SYSTEM_PROMPT, response_format_instructions],
            tools=[
                Tool(
                    search_legal_knowledge,
                    name=SEARCH_TOOL_NAME,
                    description=TOOLS[SEARCH_TOOL_NAME]["description"],
                    prepare=_offer_search,
                )
            ],
            model_settings=settings,
        )
        logger.info("Initialized LegalAgent with model: %s", self.model)

    @observe(name="agent_run", as_type="chain")
    def run(self, user_input: str, history: list = None, max_turns: int = 3) -> str:
        """Answer one question and return the full text (blocking)."""
        logger.info("input_query", extra={"query": user_input})
        try:
            result = self.agent.run_sync(
                user_input,
                message_history=to_model_messages(history),
                deps=AgentDeps(),
                usage_limits=UsageLimits(request_limit=max_turns),
            )
        except UsageLimitExceeded:
            logger.warning("max_turns_reached", extra={"turns": max_turns})
            return MAX_TURNS_MESSAGE
        return result.output


def create_agent() -> LegalAgent:
    """Factory function to create a LegalAgent instance."""
    return LegalAgent()


def run_agent_loop(agent: LegalAgent, user_input: str, history: list = None, max_turns: int = 3) -> str:
    """Helper to run the agent loop for a given input."""
    return agent.run(user_input, history=history, max_turns=max_turns)


def main():
    """Interactive loop - enter a prompt and receive results."""
    agent = LegalAgent()
    print("Agentic App (type 'quit' to exit)")
    print("-" * 50)

    while True:
        user_input = input("\nYou: ").strip()
        if not user_input or user_input.lower() in ("quit", "exit", "q"):
            print("Bye!")
            break

        try:
            print(f"\nAgent: {agent.run(user_input)}")
        except Exception as e:
            logger.error("Error: %s", e)
            print(f"\nError: {e}")


if __name__ == "__main__":
    main()
