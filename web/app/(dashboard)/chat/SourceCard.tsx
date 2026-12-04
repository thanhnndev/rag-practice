"use client";

import { useState } from "react";
import type { Source } from "@/lib/chat-utils";
import { FileText, ExternalLink } from "lucide-react";
import { SourcePreviewDialog } from "./SourcePreviewDialog";

export interface SourceCardProps {
  source: Source;
}

/**
 * Thẻ nguồn compact — mở modal xem trước theo design system (SourcePreviewDialog).
 */
export function SourceCard({ source }: SourceCardProps) {
  const [previewOpen, setPreviewOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        onClick={() => setPreviewOpen(true)}
        className="group glass-card flex h-full min-h-[72px] w-full flex-col justify-between rounded-xl border border-outline-variant/30 p-3 text-left transition-all hover:border-primary/35 hover:shadow-md hover:shadow-primary/5"
      >
        <div className="flex items-start gap-2">
          <FileText
            size={16}
            className="mt-0.5 shrink-0 text-tertiary"
            aria-hidden
          />
          <span className="line-clamp-2 text-sm font-medium leading-tight text-on-surface transition-colors group-hover:text-primary">
            {source.title}
          </span>
        </div>

        <div className="mt-auto pt-2">
          <span className="inline-flex items-center gap-1 text-xs font-medium text-primary opacity-80 transition-opacity group-hover:opacity-100">
            <ExternalLink size={12} aria-hidden />
            Xem nguồn gốc
          </span>
        </div>
      </button>

      <SourcePreviewDialog
        source={source}
        open={previewOpen}
        onOpenChange={setPreviewOpen}
      />
    </>
  );
}
