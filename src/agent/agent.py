import os
import json
import logging
from src.core.config import LOG_LEVEL, DASHSCOPE_API_KEY, DASHSCOPE_ENDPOINT, QWEN_MODEL, DEFAULT_MODEL, OPENAI_API_KEY, LANGFUSE_ENABLED
from src.core.langfuse_tracing import observe, get_current_span
from .tools import get_tool_schemas, execute_tool

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Langfuse OpenAI integration (SDK v4) — drop-in replacement for automatic tracing.
# Docs: https://github.com/langfuse/langfuse-python
# When LANGFUSE_ENABLED: import from langfuse.openai which auto-traces all calls.
# When disabled: import from standard openai.
if LANGFUSE_ENABLED:
    try:
        from langfuse.openai import OpenAI, AsyncOpenAI
        logger.info("Langfuse: using langfuse.openai (auto-tracing enabled)")
    except ImportError:
        from openai import OpenAI, AsyncOpenAI
        logger.warning("Langfuse: langfuse.openai unavailable, falling back to openai")
else:
    from openai import OpenAI, AsyncOpenAI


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


class LegalAgent:
    _active_contexts = []

    def __init__(self, model=None):
        # Use DEFAULT_MODEL (env) if no model provided
        self.model = model or DEFAULT_MODEL

        if "gpt" in self.model.lower():
            if not OPENAI_API_KEY:
                raise ValueError("OPENAI_API_KEY is not configured for GPT model.")
            self.client = OpenAI(api_key=OPENAI_API_KEY)
            self.async_client = AsyncOpenAI(api_key=OPENAI_API_KEY)
            logger.info(f"Initialized LegalAgent with OpenAI model: {self.model}")
        else:
            if not DASHSCOPE_API_KEY:
                raise ValueError("DASHSCOPE_API_KEY is not configured for Qwen model.")
            self.client = OpenAI(
                api_key=DASHSCOPE_API_KEY,
                base_url=DASHSCOPE_ENDPOINT
            )
            self.async_client = AsyncOpenAI(
                api_key=DASHSCOPE_API_KEY,
                base_url=DASHSCOPE_ENDPOINT
            )
            logger.info(f"Initialized LegalAgent with DashScope model: {self.model}")

        self.system_prompt = SYSTEM_PROMPT

    @observe(name="agent_run_stream", as_type="chain")
    def run_stream(self, user_input: str, history: list = None, max_turns: int = 3):
        logger.info("input_query", extra={"query": user_input})
        messages = [{"role": "system", "content": self.system_prompt}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_input})
        tools = get_tool_schemas()

        reflected = False
        response_prompt_added = False

        for turn in range(max_turns):
            logger.info(f"Turn {turn + 1}/{max_turns}")

            response = self.client.chat.completions.create(
                model=self.model,
                tools=tools,
                messages=messages,
                temperature=0.5,
            )

            message = response.choices[0].message
            finish_reason = response.choices[0].finish_reason

            if finish_reason != "tool_calls":
                logger.info("direct_response", extra={"turn": turn + 1, "finish_reason": finish_reason})
                if not response_prompt_added:
                    messages.append({"role": "system", "content": RESPONSE_PROMPT})
                    response_prompt_added = True
                stream = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    stream=True,
                    temperature=0.5,
                )
                for chunk in stream:
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
                return

            messages.append(message)

            if message.tool_calls:
                for tool_call in message.tool_calls:
                    func_name = tool_call.function.name
                    func_args = json.loads(tool_call.function.arguments)
                    logger.info(f"Calling tool: {func_name}({func_args})")
                    result = execute_tool(func_name, func_args)

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": str(result),
                    })

                    result_str = str(result)
                    logger.info(f"Result: {result_str[:200]}")
                    is_not_found = (
                        "không tìm thấy" in result_str.lower() or
                        "no relevant" in result_str.lower() or
                        "empty" in result_str.lower() or
                        "not found" in result_str.lower()
                    )

                    if is_not_found and not reflected:
                        reflected = True
                        logger.info("reflection_triggered", extra={"query": func_args.get('query', '')})
                        reflection = (
                            f"Truy vấn '{func_args.get('query', '')}' không có kết quả phù hợp. "
                            f"Hãy trả lời dựa trên những gì bạn có."
                        )
                        messages.append({"role": "assistant", "content": reflection})

                if not response_prompt_added:
                    messages.append({"role": "system", "content": RESPONSE_PROMPT})
                    response_prompt_added = True

    @observe(name="agent_run", as_type="chain")
    def run(self, user_input: str, history: list = None, max_turns: int = 3) -> str:
        logger.info("input_query", extra={"query": user_input})
        messages = [{"role": "system", "content": self.system_prompt}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_input})
        tools = get_tool_schemas()

        reflected = False
        response_prompt_added = False

        for turn in range(max_turns):
            logger.info(f"Turn {turn + 1}/{max_turns}")

            response = self.client.chat.completions.create(
                model=self.model,
                tools=tools,
                messages=messages,
                temperature=0.5,
            )

            message = response.choices[0].message
            finish_reason = response.choices[0].finish_reason

            if finish_reason != "tool_calls":
                logger.info("direct_response", extra={"turn": turn + 1, "finish_reason": finish_reason})
                if not response_prompt_added:
                    messages.append({"role": "system", "content": RESPONSE_PROMPT})
                    response = self.client.chat.completions.create(
                        model=self.model,
                        messages=messages,
                        temperature=0.5,
                    )
                    return response.choices[0].message.content or ""
                return message.content or ""

            messages.append(message)

            if message.tool_calls:
                for tool_call in message.tool_calls:
                    func_name = tool_call.function.name
                    func_args = json.loads(tool_call.function.arguments)
                    logger.info(f"Calling tool: {func_name}({func_args})")
                    result = execute_tool(func_name, func_args)
                    logger.info(f"Result: {str(result)[:200]}")

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": str(result),
                    })

                    result_str = str(result)
                    is_not_found = (
                        "không tìm thấy" in result_str.lower() or
                        "no relevant" in result_str.lower() or
                        "empty" in result_str.lower() or
                        "not found" in result_str.lower()
                    )

                    if is_not_found and not reflected:
                        reflected = True
                        logger.info("reflection_triggered", extra={"query": func_args.get('query', '')})
                        reflection = (
                            f"Truy vấn '{func_args.get('query', '')}' không có kết quả phù hợp. "
                            f"Hãy trả lời dựa trên những gì bạn có."
                        )
                        messages.append({"role": "assistant", "content": reflection})

                if not response_prompt_added:
                    messages.append({"role": "system", "content": RESPONSE_PROMPT})
                    response_prompt_added = True

        logger.warning("max_turns_reached", extra={"turns": max_turns})
        return "Agent reached the maximum number of processing turns."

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
            response = agent.run(user_input)
            print(f"\nAgent: {response}")
        except Exception as e:
            logger.error(f"Error: {e}")
            print(f"\nError: {e}")

def create_agent():
    """Factory function to create a LegalAgent instance."""
    return LegalAgent()

def run_agent_loop(agent: LegalAgent, user_input: str, history: list = None, max_turns: int = 3) -> str:
    """Helper to run the agent loop for a given input."""
    return agent.run(user_input, history=history, max_turns=max_turns)

if __name__ == "__main__":
    main()
