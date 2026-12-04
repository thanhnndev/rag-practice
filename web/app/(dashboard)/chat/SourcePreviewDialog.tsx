"use client";

import { useEffect, useMemo, useState } from "react";
import { corpusDocumentId, sourceHref, type Source } from "@/lib/chat-utils";
import { LegalDocument } from "@/components/shared/LegalDocument";
import { BookOpen, Loader2 } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import Link from "next/link";

function sanitizeIframeUrl(url: string): string | null {
  try {
    const u = new URL(url.trim());
    if (u.protocol !== "http:" && u.protocol !== "https:") return null;
    return u.href;
  } catch {
    return null;
  }
}

/** Build the proxied iframe URL that rewrites HTML for safe embedding. */
function toWebPreviewProxy(rawUrl: string): string {
  return `/api/proxy/web-preview?url=${encodeURIComponent(rawUrl)}`;
}

export interface SourcePreviewDialogProps {
  source: Source;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/**
 * Modal xem trước nguồn tra cứu — glass surface, token M3 / EduLaw (đồng bộ admin & chat).
 */
export function SourcePreviewDialog({
  source,
  open,
  onOpenChange,
}: SourcePreviewDialogProps) {
  const [iframeLoaded, setIframeLoaded] = useState(false);
  const safeUrl = useMemo(() => sanitizeIframeUrl(source.url), [source.url]);
  const documentId = corpusDocumentId(source.url);

  useEffect(() => {
    if (!open) return;
    setIframeLoaded(false);
  }, [open, safeUrl]);

  useEffect(() => {
    if (!open || !safeUrl || iframeLoaded) return;
    const t = window.setTimeout(() => setIframeLoaded(true), 18_000);
    return () => window.clearTimeout(t);
  }, [open, safeUrl, iframeLoaded]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        showCloseButton
        className={cn(
          "flex h-[min(88dvh,840px)] max-h-[88dvh] w-[min(96vw,1200px)] max-w-[min(96vw,1200px)] flex-col gap-0 overflow-hidden rounded-2xl border border-white/50 bg-surface-container-lowest/95 p-0 shadow-[0_8px_32px_rgba(26,86,219,0.14)] ring-1 ring-primary/10 backdrop-blur-xl sm:h-[min(90dvh,860px)] sm:max-h-[90dvh] sm:max-w-[min(96vw,1200px)]",
          "[&_[data-slot=dialog-close]]:top-4 [&_[data-slot=dialog-close]]:right-4"
        )}
      >
        <DialogHeader className="shrink-0 gap-0 border-b border-outline-variant/40 bg-surface-container-low/70 px-4 py-3 pr-14 backdrop-blur-md sm:px-5 sm:py-4 sm:pr-16">
          <div className="flex items-start gap-3">
            <div
              className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/12 text-primary shadow-sm sm:size-11"
              aria-hidden
            >
              <BookOpen className="size-5" strokeWidth={1.75} />
            </div>
            <div className="min-w-0 flex-1 space-y-2">
              <DialogTitle className="line-clamp-2 text-balance text-base font-semibold leading-snug text-on-surface sm:text-headline-lg sm:line-clamp-3">
                {source.title}
              </DialogTitle>
              <DialogDescription className="font-legal-sm text-legal-sm leading-snug text-on-surface-variant">
                <span className="sr-only">Địa chỉ nguồn:</span>
                <Link
                  href={sourceHref(source.url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="line-clamp-2 break-all text-primary underline decoration-primary/30 underline-offset-2 transition-colors hover:text-primary-container hover:decoration-primary-container"
                >
                  {documentId ? "Mở toàn văn trong tab mới" : source.url}
                </Link>
              </DialogDescription>
              <p className="font-label-caps text-[11px] font-semibold uppercase tracking-wider text-on-surface-variant/90">
                Xem trước nguồn · Luật Giáo dục AI
              </p>
            </div>
          </div>
        </DialogHeader>

        <div className="relative min-h-0 flex-1 bg-surface-container-high/40">
          {!documentId && !iframeLoaded && safeUrl && (
            <div
              className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 bg-surface-container-lowest/85 backdrop-blur-sm"
              aria-live="polite"
            >
              <Loader2
                className="size-9 animate-spin text-primary"
                aria-hidden
              />
              <span className="font-legal-sm text-on-surface-variant">
                Đang tải trang…
              </span>
            </div>
          )}
          {documentId ? (
            <div className="size-full overflow-y-auto bg-card">
              <LegalDocument id={documentId} />
            </div>
          ) : safeUrl ? (
            open && (
              <iframe
                key={safeUrl}
                src={toWebPreviewProxy(source.url)}
                title={source.title}
                className="size-full min-h-0 border-0"
                onLoad={() => setIframeLoaded(true)}
                sandbox="allow-popups"
              />
            )
          ) : (
            <div className="flex size-full min-h-0 items-center justify-center px-6 text-center">
              <p className="max-w-md font-legal-sm leading-relaxed text-on-surface-variant">
                Không thể nhúng xem trước URL này trong khung an toàn. Vui lòng
                mở trong tab mới để đối chiếu văn bản gốc.
              </p>
            </div>
          )}
        </div>

        <div className="flex shrink-0 border-t border-outline-variant/40 bg-surface-container-low/60 px-4 py-2.5 backdrop-blur-md sm:px-5 sm:py-3">
          <p className="font-legal-sm text-[13px] leading-snug text-on-surface-variant">
            Thông tin mang tính tham khảo — hãy kiểm chứng trên văn bản quy phạm
            gốc.
          </p>
        </div>
      </DialogContent>
    </Dialog>
  );
}
