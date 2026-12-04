"use client";

import { useCallback, useMemo, useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import { BookOpen, ExternalLink, Gavel } from "lucide-react";
import { parseSources, stripSourcesBlock, type Source } from "@/lib/chat-utils";
import { SourcePreviewDialog } from "@/app/(dashboard)/chat/SourcePreviewDialog";
import Link from "next/link";

export type ThreadContentView = "raw" | "markdown";

function linkLabelFromChildren(node: ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(linkLabelFromChildren).join("");
  if (
    typeof node === "object" &&
    node !== null &&
    "props" in node &&
    (node as { props?: { children?: ReactNode } }).props?.children != null
  ) {
    return linkLabelFromChildren((node as { props: { children: ReactNode } }).props.children);
  }
  return "Nguồn tham khảo";
}

function ThreadMessageSources({
  sources,
  onPreview,
}: {
  sources: Source[];
  onPreview: (s: Source) => void;
}) {
  return (
    <div className="mt-3 flex min-w-0 flex-col gap-2 border-t border-outline-variant/30 pt-3">
      <span className="font-label-caps text-[11px] font-semibold uppercase tracking-wider text-on-surface-variant">
        Căn cứ pháp lý:
      </span>
      <div className="flex min-w-0 flex-wrap gap-2">
        {sources.map((src, i) => {
          const Icon = i % 2 === 0 ? BookOpen : Gavel;
          return (
            <div key={`${src.url}-${i}`} className="flex min-w-0 max-w-full items-center gap-1">
              <button
                type="button"
                onClick={() => onPreview(src)}
                className={`flex min-w-0 max-w-full items-center gap-1.5 rounded-full border px-3 py-1.5 text-left text-[13px] font-medium transition-colors ${
                  i % 2 === 0
                    ? "border-secondary-container/50 bg-secondary-container/20 text-on-secondary-container hover:bg-secondary-container/35"
                    : "border-outline-variant/60 bg-surface-container text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface"
                }`}
              >
                <Icon className="size-4 shrink-0" aria-hidden />
                <span className="truncate">{src.title}</span>
              </button>
              <Link
                href={src.url}
                target="_blank"
                rel="noopener noreferrer"
                className={`shrink-0 rounded-full p-1.5 transition-colors ${
                  i % 2 === 0
                    ? "text-on-secondary-container/80 hover:bg-secondary-container/30 hover:text-on-secondary-container"
                    : "text-on-surface-variant/80 hover:bg-surface-container-high hover:text-on-surface"
                }`}
                aria-label={`Mở “${src.title}” trong tab mới`}
              >
                <ExternalLink className="size-3.5" aria-hidden />
              </Link>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ThreadMessageBody({
  content,
  view,
}: {
  content: string;
  view: ThreadContentView;
}) {
  const [previewSource, setPreviewSource] = useState<Source | null>(null);
  const openPreview = useCallback((title: string, url: string) => {
    setPreviewSource({ title: title.trim() || "Nguồn tham khảo", url });
  }, []);

  const sources = useMemo(() => (view === "markdown" ? parseSources(content) : []), [content, view]);
  const mdBody = useMemo(() => {
    if (view !== "markdown") return content;
    let body = sources.length > 0 ? stripSourcesBlock(content) : content;
    body = body.replace(
      /(\[\d+[^\]]*\],?\s*(?:Điều\s+\d+(?:[,\s]*Khoản\s+\d+)?)?)/gi,
      '**$1**'
    );
    return body;
  }, [content, view, sources.length]);

  if (!content.trim()) {
    return <span className="italic text-on-surface-variant">(trống)</span>;
  }
  if (view === "raw") {
    return (
      <div
        className="max-h-[min(24rem,50vh)] overflow-x-auto overflow-y-auto rounded-md border border-outline-variant/40 bg-surface-container-lowest/80 px-3 py-2 font-mono text-xs leading-relaxed text-on-surface"
        style={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}
      >
        {content}
      </div>
    );
  }

  return (
    <>
      <div className="markdown-body min-h-0 max-h-[min(24rem,50vh)] min-w-0 max-w-none overflow-x-auto overflow-y-auto rounded-md border border-outline-variant/40 bg-surface-container-lowest/50 px-3 py-2 text-sm text-on-surface [&_blockquote]:border-l-2 [&_blockquote]:border-outline-variant [&_blockquote]:pl-3 [&_h1]:text-base [&_h2]:text-sm [&_li]:my-1 [&_ol]:my-2 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:my-1.5 [&_p]:first:mt-0 [&_pre]:max-w-full [&_ul]:my-2 [&_ul]:list-disc [&_ul]:pl-5">
        <ReactMarkdown
          components={{
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            code: ({ inline, children, ...props }: any) =>
              inline ? (
                <code
                  className="rounded bg-surface-container-high px-1 py-0.5 text-xs font-mono text-on-surface"
                  {...props}
                >
                  {children}
                </code>
              ) : (
                <code
                  className="block overflow-x-auto rounded-lg bg-surface-container-lowest p-3 text-xs font-mono text-on-surface-variant"
                  {...props}
                >
                  {children}
                </code>
              ),
            pre: ({ children }) => <>{children}</>,
            strong: ({ children }) => (
              <strong className="font-semibold text-primary">
                {children}
              </strong>
            ),
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            a: ({ href, children, ...props }: any) => {
              if (!href || typeof href !== "string") {
                return <Link {...props}>{children}</Link>;
              }
              const h = href.trim();
              if (h.startsWith("mailto:") || h.startsWith("tel:")) {
                return (
                  <Link href={h} className="font-medium text-primary underline decoration-primary/35 underline-offset-2" {...props}>
                    {children}
                  </Link>
                );
              }
              if (h.startsWith("#")) {
                return (
                  <Link href={h} className="font-medium text-primary underline decoration-primary/35 underline-offset-2" {...props}>
                    {children}
                  </Link>
                );
              }
              const isHttp = /^https?:\/\//i.test(h);
              const label = linkLabelFromChildren(children);
              return (
                <span className="my-0.5 inline-flex flex-wrap items-center gap-1 align-baseline">
                  <Link
                    href={h}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-0.5 font-medium text-primary underline decoration-primary/40 underline-offset-2 hover:decoration-primary"
                    {...props}
                  >
                    {children}
                    <ExternalLink className="size-3 shrink-0 opacity-80" aria-hidden />
                  </Link>
                  {isHttp ? (
                    <button
                      type="button"
                      onClick={() => openPreview(label, h)}
                      className="inline-flex shrink-0 rounded-md p-0.5 text-on-secondary-container transition-colors hover:bg-secondary-container/25"
                      aria-label={`Xem trước trong ứng dụng: ${label}`}
                    >
                      <BookOpen className="size-3.5" aria-hidden />
                    </button>
                  ) : null}
                </span>
              );
            },
          }}
        >
          {mdBody}
        </ReactMarkdown>
      </div>
      {sources.length > 0 ? (
        <ThreadMessageSources sources={sources} onPreview={setPreviewSource} />
      ) : null}
      {previewSource ? (
        <SourcePreviewDialog
          source={previewSource}
          open
          onOpenChange={(open) => {
            if (!open) setPreviewSource(null);
          }}
        />
      ) : null}
    </>
  );
}

export function ThreadViewToggle({
  value,
  onChange,
  ariaLabel = "Cách hiển thị nội dung tin nhắn",
}: {
  value: ThreadContentView;
  onChange: (v: ThreadContentView) => void;
  ariaLabel?: string;
}) {
  return (
    <div
      className="inline-flex rounded-lg border border-outline-variant/50 bg-surface-container-low/50 p-0.5"
      role="group"
      aria-label={ariaLabel}
    >
      <button
        type="button"
        onClick={() => onChange("markdown")}
        className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
          value === "markdown"
            ? "bg-primary-container/25 text-primary-deep shadow-sm"
            : "text-on-surface-variant hover:bg-surface-container-high/80"
        }`}
      >
        Markdown
      </button>
      <button
        type="button"
        onClick={() => onChange("raw")}
        className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
          value === "raw"
            ? "bg-primary-container/25 text-primary-deep shadow-sm"
            : "text-on-surface-variant hover:bg-surface-container-high/80"
        }`}
      >
        Raw
      </button>
    </div>
  );
}
