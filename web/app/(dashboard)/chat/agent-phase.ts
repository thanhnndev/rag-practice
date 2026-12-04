import type { AgentStreamPhase } from "@/lib/api/types";

/** Nhãn chi tiết từng phase SSE — dùng cho panel suy nghĩ / tiến trình */
export const PHASE_COPY: Record<
  Exclude<AgentStreamPhase, "idle">,
  { label: string; detail: string }
> = {
  connecting: {
    label: "Kết nối",
    detail: "Đang mở luồng phản hồi từ máy chủ…",
  },
  routing: {
    label: "Định tuyến",
    detail:
      "Phân tích câu hỏi và chọn luồng trả lời phù hợp (FAQ / chitchat / tác nhân).",
  },
  agent: {
    label: "Tác nhân",
    detail:
      "Chuẩn bị ngữ cảnh hội thoại và gọi mô hình — có thể mất vài giây khi khởi động lạnh.",
  },
  tool: {
    label: "Công cụ",
    detail: "Đang thực thi tra cứu GraphRAG / văn bản giáo dục…",
  },
  generating: {
    label: "Phản hồi",
    detail:
      "Đang sinh từng đoạn văn bản; kiểm tra trích dẫn ở cuối khi hoàn tất.",
  },
};
