"use client";

import { useState } from "react";
import { Copy, ThumbsUp, ThumbsDown, Check } from "lucide-react";

export interface FeedbackButtonsProps {
  messageId: string;
  currentFeedback: number | null;
  feedbackText: string;
  /** Nội dung sao chép (markdown/plain) — template inchat: nút content_copy */
  copyText?: string;
  onSubmit: (messageId: string, value: 1 | -1 | 0, text?: string) => void;
  onTextChange: (text: string) => void;
}

export function FeedbackButtons({
  messageId,
  currentFeedback,
  feedbackText,
  copyText,
  onSubmit,
  onTextChange,
}: FeedbackButtonsProps) {
  const [showTextInput, setShowTextInput] = useState(false);
  const [pendingFeedback, setPendingFeedback] = useState<1 | -1 | null>(null);
  const [copied, setCopied] = useState(false);

  function handleClick(value: 1 | -1) {
    const newValue = currentFeedback === value ? 0 : value;
    if (newValue === 0) {
      setPendingFeedback(null);
      onSubmit(messageId, newValue);
      setShowTextInput(false);
    } else {
      setPendingFeedback(value);
      setShowTextInput(true);
      onSubmit(messageId, newValue);
    }
  }

  function handleTextSubmit() {
    const selectedFeedback =
      pendingFeedback ?? (currentFeedback === 1 || currentFeedback === -1 ? currentFeedback : null);
    if (feedbackText.trim() && selectedFeedback !== null) {
      onSubmit(messageId, selectedFeedback, feedbackText);
    }
    setShowTextInput(false);
    setPendingFeedback(null);
    onTextChange("");
  }

  async function handleCopy() {
    if (!copyText?.trim()) return;
    try {
      await navigator.clipboard.writeText(copyText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      /* ignore */
    }
  }

  const iconBtn =
    "inline-flex size-10 shrink-0 items-center justify-center rounded-xl border border-transparent text-on-surface-variant transition-colors hover:border-outline-variant/40 hover:bg-surface-container-high hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-primary)]/35 focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--color-surface)]";

  return (
    <div className="mt-3 w-full min-w-0">
      <div
        className="flex w-full min-w-0 flex-col gap-0 rounded-2xl border border-outline-variant/30 bg-surface-container-low/75 p-1 shadow-[0_1px_0_rgba(255,255,255,0.5)_inset] backdrop-blur-sm sm:flex-row sm:items-center sm:gap-0"
        role="toolbar"
        aria-label="Sao chép và đánh giá câu trả lời"
      >
        {copyText?.trim() ? (
          <>
            <button
              type="button"
              onClick={() => void handleCopy()}
              className={`${iconBtn} sm:rounded-l-[0.85rem] sm:rounded-r-none`}
              title={copied ? "Đã sao chép" : "Sao chép nội dung"}
            >
              {copied ? (
                <Check size={20} className="text-[var(--color-secondary)]" aria-hidden />
              ) : (
                <Copy size={20} aria-hidden />
              )}
              <span className="sr-only">{copied ? "Đã sao chép" : "Sao chép"}</span>
            </button>
            <div
              className="hidden h-8 w-px shrink-0 self-center bg-outline-variant/45 sm:block"
              aria-hidden
            />
          </>
        ) : null}

        <div className="flex min-w-0 flex-1 items-center justify-start gap-0.5 sm:justify-start sm:px-1">
          <button
            type="button"
            onClick={() => handleClick(1)}
            className={`${iconBtn} ${
              currentFeedback === 1
                ? "border-secondary-container/50 bg-secondary-container/40 text-on-secondary-container hover:text-on-secondary-container"
                : ""
            } ${copyText?.trim() ? "sm:rounded-none" : "sm:rounded-l-[0.85rem] sm:rounded-r-none"}`}
            title="Phản hồi tốt"
            aria-pressed={currentFeedback === 1}
            aria-label={
              currentFeedback === 1 ? "Bỏ thích câu trả lời" : "Đánh giá tốt"
            }
          >
            <ThumbsUp size={20} strokeWidth={2} aria-hidden />
          </button>
          <button
            type="button"
            onClick={() => handleClick(-1)}
            className={`${iconBtn} ${
              currentFeedback === -1
                ? "border-error/35 bg-error/10 text-error hover:text-error"
                : ""
            } ${copyText?.trim() ? "sm:rounded-none sm:rounded-r-[0.85rem]" : "sm:rounded-l-none sm:rounded-r-[0.85rem]"}`}
            title="Phản hồi chưa tốt"
            aria-pressed={currentFeedback === -1}
            aria-label={
              currentFeedback === -1
                ? "Bỏ không thích"
                : "Đánh giá chưa tốt"
            }
          >
            <ThumbsDown size={20} strokeWidth={2} aria-hidden />
          </button>
        </div>
      </div>

      {showTextInput && currentFeedback !== 0 && (
        <div className="mt-3 flex flex-col gap-3 rounded-2xl border border-outline-variant/35 bg-surface-container-lowest/90 p-4 shadow-sm backdrop-blur-sm">
          <label className="text-sm font-medium text-[var(--color-on-surface)]" htmlFor={`feedback-note-${messageId}`}>
            Góp ý thêm <span className="font-normal text-[var(--color-on-surface-variant)]">(không bắt buộc)</span>
          </label>
          <textarea
            id={`feedback-note-${messageId}`}
            value={feedbackText}
            onChange={(e) => onTextChange(e.target.value)}
            placeholder={
              currentFeedback === 1
                ? "Bạn thích điều gì ở câu trả lời này?"
                : "Bạn có thể góp ý để cải thiện câu trả lời?"
            }
            maxLength={500}
            rows={4}
            className="min-h-[6.5rem] w-full resize-y rounded-xl border border-outline-variant/55 bg-surface-container-low px-3.5 py-3 text-sm leading-relaxed text-[var(--color-on-surface)] placeholder:text-[var(--color-on-surface-variant)]/80 focus:border-[var(--color-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--color-primary)]/25"
            aria-label="Nội dung góp ý tùy chọn"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs tabular-nums text-[var(--color-on-surface-variant)]">
              {feedbackText.length}/500
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setShowTextInput(false);
                  setPendingFeedback(null);
                  onTextChange("");
                }}
                className="rounded-xl border border-outline-variant/50 bg-surface-container/60 px-4 py-2 text-sm font-medium text-[var(--color-on-surface)] transition-colors hover:bg-surface-container-high"
              >
                Hủy
              </button>
              <button
                type="button"
                onClick={handleTextSubmit}
                className="rounded-xl bg-[var(--color-primary)] px-4 py-2 text-sm font-medium text-[var(--color-on-primary)] shadow-sm transition-opacity hover:opacity-92"
              >
                Gửi
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
