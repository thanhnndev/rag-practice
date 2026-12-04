"use client";

import { Check, Loader2 } from "lucide-react";

import { Marker, MarkerContent, MarkerIcon } from "@/components/ui/marker";

export interface ThinkingStep {
  id: string;
  tool_name: string;
  input: string;
  output?: string;
  started_at: string;
  completed_at?: string;
}

const TOOL_LABELS: Record<string, string> = {
  search_legal_knowledge: "Tra cứu văn bản pháp luật",
};

export function toolLabel(name: string | null | undefined): string {
  const key = name?.trim() ?? "";
  return TOOL_LABELS[key] ?? (key.replace(/_/g, " ") || "công cụ");
}

/** Tool input arrives as JSON arguments; show the search query rather than the raw object. */
function stepDetail(input: string): string {
  try {
    const args: unknown = JSON.parse(input);
    if (args && typeof args === "object") {
      const query = (args as { query?: unknown }).query;
      if (typeof query === "string") return query;
      if (Object.keys(args).length === 0) return "";
    }
  } catch {
    // plain text input
  }
  return input;
}

export function ThinkingStepsList({ steps }: { steps: ThinkingStep[] }) {
  return (
    <ul className="flex flex-col gap-2">
      {steps.map((step) => {
        const done = !!step.completed_at;
        const detail = stepDetail(step.input);
        return (
          <li key={step.id} className="animate-fade-up motion-reduce:animate-none">
            <Marker className="items-start">
              <MarkerIcon className="mt-0.5">
                {done ? (
                  <Check className="text-secondary" />
                ) : (
                  <Loader2 className="animate-spin text-primary motion-reduce:animate-none" />
                )}
              </MarkerIcon>
              <MarkerContent className={done ? undefined : "shimmer"}>
                {toolLabel(step.tool_name)}
                {detail ? <span className="opacity-75"> · “{detail}”</span> : null}
              </MarkerContent>
            </Marker>
          </li>
        );
      })}
    </ul>
  );
}
