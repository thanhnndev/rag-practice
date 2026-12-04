import { CheckCircle2, AlertCircle, Trash2 } from "lucide-react";
import type { StreamStatus } from "@/lib/api/types";

export interface ChatTopBarProps {
  sessionTitle: string;
  streamStatus: StreamStatus;
  /** Hiện nút xóa phiên (chỉ khi đang mở cuộc trò chuyện đã lưu). */
  showDeleteSession?: boolean;
  /** Vô hiệu khi đang stream / gửi tin. */
  deleteDisabled?: boolean;
  /** Mở bước xác nhận xóa (dialog ở parent). */
  onDeleteSession?: () => void;
}

/**
 * Sticky top bar — title + stream status (navigation lives in app shell sidebar).
 */
export function ChatTopBar({
  sessionTitle,
  streamStatus,
  showDeleteSession = false,
  deleteDisabled = false,
  onDeleteSession,
}: ChatTopBarProps) {
  const isConnected = streamStatus === "idle" || streamStatus === "streaming";
  const isError = streamStatus === "error";

  return (
    <div className="z-10 flex min-w-0 shrink-0 items-center justify-between gap-3 border-b border-outline-variant/20 bg-surface/85 px-4 py-3 backdrop-blur-xl supports-[backdrop-filter]:bg-surface/70">
      <span className="min-w-0 flex-1 truncate text-body-md font-semibold text-on-surface">
        {sessionTitle}
      </span>

      <div className="flex shrink-0 items-center gap-2">
        {showDeleteSession && onDeleteSession ? (
          <button
            type="button"
            onClick={onDeleteSession}
            disabled={deleteDisabled}
            title={deleteDisabled ? "Chờ kết thúc phản hồi để xóa" : "Xóa cuộc trò chuyện này"}
            className="inline-flex size-10 items-center justify-center rounded-xl border border-outline-variant/40 text-[var(--color-on-surface-variant)] transition-colors hover:border-[var(--color-error)]/35 hover:bg-[var(--color-error)]/10 hover:text-[var(--color-error)] disabled:pointer-events-none disabled:opacity-40"
            aria-label="Xóa cuộc trò chuyện"
          >
            <Trash2 className="size-[18px]" aria-hidden />
          </button>
        ) : null}

        <div
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-colors ${
            isConnected
              ? "bg-secondary-container/25 text-secondary"
              : isError
                ? "bg-error-container/30 text-error"
                : ""
          }`}
          role="status"
          aria-live="polite"
        >
          {isConnected ? (
            <>
              <CheckCircle2 size={12} aria-hidden />
              <span>Đã kết nối</span>
            </>
          ) : isError ? (
            <>
              <AlertCircle size={12} aria-hidden />
              <span>Lỗi kết nối</span>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
