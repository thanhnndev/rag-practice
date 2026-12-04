"use client";

import { Loader2, CheckCircle2 } from "lucide-react";

export interface ThinkingStep {
  id: string;
  tool_name: string;
  input: string;
  output?: string;
  started_at: string;
  completed_at?: string;
}

export interface ThinkingStepsListProps {
  steps: ThinkingStep[];
  /** legacy: bordered card + mono labels; inchat: template rows under &lt;details&gt; */
  variant?: "legacy" | "inchat";
}

function formatToolName(name: string): string {
  const n = name?.trim() || "công cụ";
  return n.replace(/_/g, " ");
}

export function ThinkingStepsList({
  steps,
  variant = "legacy",
}: ThinkingStepsListProps) {
  if (steps.length === 0) return null;

  if (variant === "inchat") {
    return (
      <ul className="flex flex-col gap-2.5 font-legal-sm">
        {steps.map((step, i) => {
          const done = !!step.completed_at;
          const staggerMs = Math.min(i, 18) * 52;
          return (
            <li
              key={step.id}
              className="animate-agent-step-in motion-reduce:animate-none flex items-start gap-2"
              style={{ animationDelay: `${staggerMs}ms` }}
            >
              {done ? (
                <CheckCircle2
                  className="mt-0.5 size-4 shrink-0 text-secondary motion-safe:transition-transform motion-safe:duration-300 motion-safe:[transition-timing-function:cubic-bezier(0.16,1,0.3,1)] motion-safe:hover:scale-110"
                  aria-hidden
                />
              ) : (
                <span className="relative mt-0.5 flex size-4 shrink-0 items-center justify-center" aria-hidden>
                  <Loader2 className="size-4 shrink-0 text-primary motion-safe:animate-spin motion-reduce:animate-none" />
                </span>
              )}
              <span
                className={
                  done ? "text-on-surface-variant" : "font-medium text-on-surface"
                }
              >
                {done ? (
                  <>
                    Đã thực hiện{" "}
                    <strong className="font-medium text-on-surface">
                      {formatToolName(step.tool_name)}
                    </strong>
                    {step.input ? (
                      <span className="mt-1 block text-[13px] font-normal leading-snug text-on-surface-variant">
                        {step.input.length > 140
                          ? `${step.input.slice(0, 137)}…`
                          : step.input}
                      </span>
                    ) : null}
                  </>
                ) : (
                  <>
                    Đang thực hiện{" "}
                    <strong className="font-medium text-on-surface">
                      {formatToolName(step.tool_name)}
                    </strong>
                    …
                  </>
                )}
              </span>
            </li>
          );
        })}
      </ul>
    );
  }

  return (
    <div className="mb-3 glass-card rounded-lg px-3 py-2.5">
      <p className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
        Chuỗi công cụ
      </p>
      <ul className="space-y-2">
        {steps.map((step) => {
          const isRunning = !step.completed_at;
          return (
            <li key={step.id} className="flex items-start gap-2 text-xs">
              {isRunning ? (
                <Loader2
                  size={12}
                  className="mt-0.5 shrink-0 animate-spin text-primary"
                  aria-label="Đang chạy"
                />
              ) : (
                <CheckCircle2
                  size={12}
                  className="mt-0.5 shrink-0 text-tertiary"
                  aria-label="Hoàn tất"
                />
              )}
              <span
                className={
                  isRunning
                    ? "text-on-surface"
                    : "text-on-surface-variant line-through decoration-on-surface-variant/50"
                }
              >
                <span className="font-mono text-[11px] text-primary">
                  {step.tool_name}
                </span>
                {step.input ? (
                  <span className="mt-0.5 block break-all font-mono text-[10px] text-on-surface-variant opacity-90">
                    {step.input.length > 180
                      ? `${step.input.slice(0, 180)}…`
                      : step.input}
                  </span>
                ) : null}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
