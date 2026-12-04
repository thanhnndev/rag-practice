"use client";

import React from "react";
import {
  Lightbulb,
  Wifi,
  Wrench,
  Clock3,
  Search,
  AlertTriangle,
  MessageSquare,
} from "lucide-react";

/* ------------------------------------------------------------------ */
/*  Error Code Types                                                    */
/* ------------------------------------------------------------------ */

type ErrorCode =
  | "no_session_selected"
  | "network_error"
  | "backend_unreachable"
  | "llm_timeout"
  | "empty_search_result"
  | "generic";

interface ErrorInfo {
  message: string;
  suggestion: string;
  icon: React.ComponentType<{ size?: number; className?: string }>;
}

/* ------------------------------------------------------------------ */
/*  Error Map & Classifier                                             */
/* ------------------------------------------------------------------ */

const ERROR_MAP: Record<string, ErrorInfo> = {
  no_session_selected: {
    message: "Vui lòng chọn hoặc tạo một cuộc trò chuyện trước.",
    suggestion: "Nhấn '+ New' để bắt đầu cuộc trò chuyện mới.",
    icon: MessageSquare,
  },
  network_error: {
    message: "Mất kết nối đến máy chủ.",
    suggestion: "Kiểm tra kết nối internet và thử lại.",
    icon: Wifi,
  },
  backend_unreachable: {
    message: "Không thể kết nối đến máy chủ backend.",
    suggestion: "Liên hệ quản trị viên nếu vấn đề tiếp tục.",
    icon: Wrench,
  },
  llm_timeout: {
    message: "Phản hồi mất nhiều thời gian hơn dự kiến.",
    suggestion: "Thử câu hỏi ngắn hơn hoặc cụ thể hơn.",
    icon: Clock3,
  },
  empty_search_result: {
    message: "Tôi không tìm thấy thông tin cụ thể.",
    suggestion: "Bạn có thể thử hỏi cụ thể hơn về...",
    icon: Search,
  },
  generic: {
    message: "Đã xảy ra lỗi. Vui lòng thử lại.",
    suggestion: "Nếu vấn đề tiếp tục, hãy liên hệ quản trị viên.",
    icon: AlertTriangle,
  },
};

function classifyError(statusCode: number | null, errorText: string): ErrorCode {
  // HTTP-level errors
  if (statusCode === null || statusCode === 0) return "network_error";
  if (statusCode === 401) return "no_session_selected";
  if (statusCode === 503 || statusCode === 502 || statusCode === 504) return "backend_unreachable";
  if (statusCode === 504) return "llm_timeout";
  if (statusCode === 404 && errorText.includes("session")) return "no_session_selected";

  // Text-based heuristics for SSE error events
  const lower = errorText.toLowerCase();
  if (lower.includes("timeout") || lower.includes("timed out")) return "llm_timeout";
  if (lower.includes("connection") || lower.includes("network") || lower.includes("fetch")) return "network_error";
  if (lower.includes("unreachable") || lower.includes("backend") || lower.includes("503")) return "backend_unreachable";
  if (lower.includes("no session") || lower.includes("session not found")) return "no_session_selected";

  return "generic";
}

/* ------------------------------------------------------------------ */
/*  Props & Component                                                  */
/* ------------------------------------------------------------------ */

export interface ErrorMessageProps {
  statusCode: number | null;
  errorText: string;
}

export function ErrorMessage({ statusCode, errorText }: ErrorMessageProps) {
  const code = classifyError(statusCode, errorText);
  const info = ERROR_MAP[code];

  return (
    <div className="rounded-xl border border-error/30 bg-error/10 backdrop-blur-xl px-4 py-3">
      <div className="flex items-start gap-3">
        <info.icon size={20} className="mt-0.5 shrink-0 text-error" />
        <div>
          <p className="text-sm font-medium text-error">
            {info.message}
          </p>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-error">
            <Lightbulb size={12} className="shrink-0" />
            {info.suggestion}
          </p>
        </div>
      </div>
    </div>
  );
}

// Re-export types for use by page.tsx
export type { ErrorCode, ErrorInfo };