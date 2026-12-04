"use client";

import { useEffect, useState } from "react";
import { Brain, ChevronDown } from "lucide-react";
import type { AgentStreamPhase } from "@/lib/api/types";
import { PHASE_COPY } from "./agent-phase";
import type { ThinkingStep } from "./ThinkingStepsList";
import { ThinkingStepsList } from "./ThinkingStepsList";

function getSummaryLabel(
  phase: AgentStreamPhase,
  tool: string | null | undefined
): string {
  if (phase === "tool" && tool?.trim()) {
    return `Đang chạy: ${tool.trim()}…`;
  }
  const labels: Partial<Record<AgentStreamPhase, string>> = {
    connecting: "Đang kết nối luồng phản hồi…",
    routing: "Đang phân tích câu hỏi…",
    agent: "Đang chuẩn bị tác nhân…",
    tool: "Đang tra cứu dữ liệu pháp lý…",
    generating: "Đang soạn phản hồi…",
  };
  return labels[phase] ?? "Đang xử lý…";
}

function phaseDetailText(phase: AgentStreamPhase): string {
  if (phase === "idle") {
    return "Đang khởi chạy luồng phản hồi…";
  }
  return PHASE_COPY[phase].detail;
}

export interface CollapsibleThinkingProps {
  steps: ThinkingStep[];
  phase: AgentStreamPhase;
  activeToolName?: string | null;
}

/**
 * Panel “suy nghĩ” dạng &lt;details&gt; theo template inchat-design-page.
 */
export function CollapsibleThinking({
  steps,
  phase,
  activeToolName,
}: CollapsibleThinkingProps) {
  const [open, setOpen] = useState(true);

  useEffect(() => {
    if (steps.length > 0) setOpen(true);
  }, [steps.length]);

  return (
    <details
      className="animate-agent-flow-panel relative w-full max-w-xl overflow-hidden rounded-lg border border-outline-variant/55 bg-surface-container-lowest shadow-sm ring-1 ring-primary/[0.08] motion-reduce:animate-none motion-reduce:ring-0"
      open={open}
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary className="animate-agent-rail-shimmer relative flex cursor-pointer list-none items-center gap-3 overflow-hidden bg-surface-container-low px-4 py-2.5 transition-colors hover:bg-surface-container [&::-webkit-details-marker]:hidden">
        <span
          className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-linear-to-r from-transparent via-primary/35 to-transparent opacity-70"
          aria-hidden
        />
        <span
          className="agent-rail-sweep pointer-events-none absolute inset-y-0 left-1/4 w-[42%] bg-linear-to-r from-transparent via-primary/18 to-transparent"
          aria-hidden
        />
        <span className="relative flex size-9 shrink-0 items-center justify-center rounded-full bg-primary/12 ring-1 ring-primary/[0.22] animate-streaming-glow motion-reduce:animate-none motion-reduce:shadow-none">
          <Brain className="size-[1.15rem] shrink-0 text-primary" aria-hidden />
        </span>
        <span className="relative font-legal-sm flex-1 font-medium text-on-surface">
          {getSummaryLabel(phase, activeToolName)}
        </span>
        <ChevronDown
          className={`relative size-4 shrink-0 text-on-surface-variant transition-transform duration-300 ease-out ${open ? "rotate-180" : ""}`}
          aria-hidden
        />
      </summary>
      <div className="border-t border-outline-variant/40 bg-surface-container-lowest p-4 animate-fade-up">
        {steps.length > 0 ? (
          <ThinkingStepsList steps={steps} variant="inchat" />
        ) : (
          <div
            className="flex flex-col gap-3 font-legal-sm leading-relaxed text-on-surface-variant"
            aria-busy="true"
          >
            <div className="typing-bounce pl-1" aria-hidden>
              <span className="typing-dot" />
              <span className="typing-dot" />
              <span className="typing-dot" />
            </div>
            <p className="pl-1">{phaseDetailText(phase)}</p>
          </div>
        )}
      </div>
    </details>
  );
}
