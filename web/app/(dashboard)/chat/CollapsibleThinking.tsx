"use client";

import { Loader2 } from "lucide-react";

import { Marker, MarkerContent, MarkerIcon } from "@/components/ui/marker";
import type { AgentStreamPhase } from "@/lib/api/types";

import { PHASE_COPY } from "./agent-phase";
import { ThinkingStepsList, type ThinkingStep } from "./ThinkingStepsList";

export interface CollapsibleThinkingProps {
  steps: ThinkingStep[];
  phase: AgentStreamPhase;
}

/** Agent progress while a reply streams: finished tool calls plus the current phase. */
export function CollapsibleThinking({ steps, phase }: CollapsibleThinkingProps) {
  const running = steps.some((step) => !step.completed_at);
  const status = phase === "idle" ? "Đang khởi chạy…" : PHASE_COPY[phase].detail;

  return (
    <div className="flex flex-col gap-2">
      <ThinkingStepsList steps={steps} />
      {!running && phase !== "generating" && (
        <Marker role="status">
          <MarkerIcon>
            <Loader2 className="animate-spin motion-reduce:animate-none" />
          </MarkerIcon>
          <MarkerContent className="shimmer">{status}</MarkerContent>
        </Marker>
      )}
    </div>
  );
}
