"use client";

import { useId, useState } from "react";
import type { Source } from "@/lib/chat-utils";
import { ChevronDown, ExternalLink } from "lucide-react";
import { SourcePreviewDialog } from "./SourcePreviewDialog";

export interface SourceReferenceLinkProps {
  source: Source;
}

/**
 * Expandable row: click header to show URL; click URL opens modal xem trước (SourcePreviewDialog).
 */
export function SourceReferenceLink({ source }: SourceReferenceLinkProps) {
  const [expanded, setExpanded] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const panelId = useId();

  return (
    <>
      <div className="overflow-hidden rounded-xl border border-secondary-container/45 bg-secondary-container/10 backdrop-blur-sm">
        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left text-sm text-on-surface transition-colors hover:bg-secondary-container/15"
          aria-expanded={expanded}
          aria-controls={panelId}
        >
          <span className="flex min-w-0 flex-1 items-center gap-2">
            <ChevronDown
              size={14}
              className={`shrink-0 text-secondary transition-transform ${expanded ? "rotate-180" : ""}`}
              aria-hidden
            />
            <span className="truncate font-medium">{source.title}</span>
          </span>
          <span className="shrink-0 text-xs text-on-surface-variant">
            {expanded ? "Thu gọn" : "Mở rộng"}
          </span>
        </button>
        {expanded && (
          <div
            id={panelId}
            className="border-t border-secondary-container/35 px-3 py-2.5 text-xs text-on-surface-variant"
          >
            <button
              type="button"
              onClick={() => setPreviewOpen(true)}
              className="inline-flex max-w-full items-start gap-2 break-all text-left text-on-secondary-container underline-offset-2 hover:text-secondary hover:underline"
            >
              <ExternalLink size={14} className="mt-0.5 shrink-0" aria-hidden />
              <span>{source.url}</span>
            </button>
          </div>
        )}
      </div>

      <SourcePreviewDialog
        source={source}
        open={previewOpen}
        onOpenChange={setPreviewOpen}
      />
    </>
  );
}
