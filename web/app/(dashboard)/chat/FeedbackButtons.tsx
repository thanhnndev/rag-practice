"use client";

import { useState } from "react";
import { Copy, ThumbsUp, ThumbsDown, Check } from "lucide-react";

import { Button } from "@/components/ui/button";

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

  return (
    <div className="w-full min-w-0">
      <div className="flex items-center gap-0.5" role="toolbar" aria-label="Sao chép và đánh giá câu trả lời">
        {copyText?.trim() ? (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={() => void handleCopy()}
            title={copied ? "Đã sao chép" : "Sao chép nội dung"}
            aria-label={copied ? "Đã sao chép" : "Sao chép"}
          >
            {copied ? <Check className="text-secondary" aria-hidden /> : <Copy aria-hidden />}
          </Button>
        ) : null}
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={() => handleClick(1)}
          className={currentFeedback === 1 ? "bg-secondary/10 text-secondary" : undefined}
          title="Phản hồi tốt"
          aria-pressed={currentFeedback === 1}
          aria-label={currentFeedback === 1 ? "Bỏ thích câu trả lời" : "Đánh giá tốt"}
        >
          <ThumbsUp aria-hidden />
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={() => handleClick(-1)}
          className={currentFeedback === -1 ? "bg-destructive/10 text-destructive" : undefined}
          title="Phản hồi chưa tốt"
          aria-pressed={currentFeedback === -1}
          aria-label={currentFeedback === -1 ? "Bỏ không thích" : "Đánh giá chưa tốt"}
        >
          <ThumbsDown aria-hidden />
        </Button>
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
