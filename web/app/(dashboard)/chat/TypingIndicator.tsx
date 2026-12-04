"use client";

export function TypingIndicator() {
  return (
    <div className="flex justify-start">
      <div className="max-w-[80%] rounded-2xl glass-agentic px-4 py-3">
        <div className="flex items-center gap-1 text-sm text-[var(--color-on-surface-variant)]">
          <span>Đang phản hồi...</span>
            <span className="flex gap-0.5">
            <span className="typing-dot ai-pulse-dot" />
            <span className="typing-dot ai-pulse-dot" />
            <span className="typing-dot ai-pulse-dot" />
          </span>
        </div>
      </div>
    </div>
  );
}