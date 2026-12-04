"use client";

import { useCallback, useRef, useState, type ComponentProps } from "react";
import ReactMarkdown from "react-markdown";
import { Pencil, User, Bot, BookOpen, Gavel, ExternalLink, FileText } from "lucide-react";

import type { Message, StreamStatus, AgentStreamPhase } from "@/lib/api/types";
import { parseSources, stripSourcesBlock } from "@/lib/chat-utils";
import type { Source } from "@/lib/chat-utils";
import type { ThinkingStep } from "./ThinkingStepsList";
import { CollapsibleThinking } from "./CollapsibleThinking";
import { FeedbackButtons } from "./FeedbackButtons";
import { SourcePreviewDialog } from "./SourcePreviewDialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import Link from "next/link";

export interface MessageBubbleProps {
  message: Message;
  onFeedback: (messageId: string, value: 1 | -1 | 0, text?: string) => void;
  thinkingSteps: ThinkingStep[];
  feedbackText: string;
  onFeedbackTextChange: (text: string) => void;
  streamStatus: StreamStatus;
  agentPhase: AgentStreamPhase;
  errorStatusCode?: number | null;
  streamError?: string | null;
  onStartEdit?: (message: Message) => void;
  isIdle?: boolean;
}

export function MessageBubble({
  message,
  onFeedback,
  thinkingSteps,
  feedbackText,
  onFeedbackTextChange,
  streamStatus,
  agentPhase,
  errorStatusCode: _errorStatusCode,
  streamError: _streamError,
  onStartEdit,
  isIdle: _isIdle,
}: MessageBubbleProps) {
  const [previewSource, setPreviewSource] = useState<Source | null>(null);
  const [activeCitation, setActiveCitation] = useState<string | null>(null);
  const [citationSide, setCitationSide] = useState<"bottom" | "top">("top");
  const citationRefs = useRef<Map<string, HTMLElement>>(new Map());
  const isStreaming = message.id === "streaming" && message.role === "assistant";
  const showThinkingPanel = isStreaming && streamStatus === "streaming";
  const runningToolName =
    thinkingSteps.find((s) => !s.completed_at)?.tool_name ?? null;
  const assistantSources: Source[] =
    message.role === "assistant" && !isStreaming
      ? parseSources(message.content)
      : [];
  let assistantMarkdownBody =
    message.role === "assistant" && !isStreaming && assistantSources.length > 0
      ? stripSourcesBlock(message.content)
      : message.content;

  // Wrap inline citations in ** for ReactMarkdown strong rendering
  if (message.role === "assistant" && !isStreaming) {
    assistantMarkdownBody = assistantMarkdownBody.replace(
      /(\[\d+[^\]]*\],?\s*(?:Điều\s+\d+(?:[,\s]*Khoản\s+\d+)?)?)/gi,
      '**$1**'
    );
  }

  const isCitationText = useCallback((text: unknown): text is string => {
    if (typeof text !== "string") return false;
    return /^\[\d+[^\]]*\]/i.test(text.trim()) ||
      /^(?:Điều|Khoản|Thông\s+tư|Nghị\s+định|Luật|Quyết\s+định|Chỉ\s+thị)/i.test(text.trim());
  }, []);

  const findSourceForCitation = useCallback((text: string): Source | undefined => {
    const docIdMatch = text.match(/\[(\d+\/\d+[^\]]*)\]/);
    const docId = docIdMatch?.[1]?.toLowerCase();
    if (!docId) return assistantSources[0];
    return assistantSources.find((s) => {
      const title = s.title.toLowerCase();
      if (title.includes(docId)) return true;
      const url = s.url.toLowerCase();
      if (url.includes(docId)) return true;
      const titleDocNumber = title.match(/(\d+\/\d+[^\s,]*)/)?.[1]?.toLowerCase();
      if (titleDocNumber && docId.includes(titleDocNumber)) return true;
      return false;
    }) ?? (assistantSources.length > 0 ? assistantSources[0] : undefined);
  }, [assistantSources]);

  const handleCitationToggle = useCallback((text: string) => {
    if (activeCitation === text) {
      setActiveCitation(null);
      return;
    }

    const el = citationRefs.current.get(text);
    if (el) {
      const rect = el.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const spaceRight = vw - rect.right;
      const spaceLeft = rect.left;
      const spaceBottom = vh - rect.bottom;
      const spaceTop = rect.top;

      // Pick side (top/bottom) with most available space
      if (spaceBottom < 200 && spaceTop > spaceBottom) {
        setCitationSide("top");
      } else if (spaceRight < 280 && spaceRight < spaceLeft) {
        setCitationSide("bottom");
      } else {
        setCitationSide("top");
      }
    }

    setActiveCitation(text);
  }, [activeCitation]);

  return (
    <div
      className={`flex w-full min-w-0 gap-3 sm:gap-4 ${message.role === "user" ? "justify-end" : "justify-start"}`}
    >
      {message.role === "user" && (
        <>
          <div
            className={`group relative min-w-0 max-w-[min(75%,42rem)] rounded-xl rounded-tr-sm bg-primary-container px-5 py-3.5 text-on-primary-container shadow-[0_4px_12px_rgba(26,86,219,0.08)]`}
          >
            <p className="font-body-md whitespace-pre-wrap leading-relaxed">
              {message.content}
            </p>
            {message.id !== "streaming" && streamStatus === "idle" && onStartEdit && (
              <button
                type="button"
                onClick={() => onStartEdit(message)}
                className="absolute right-2 top-2 rounded p-1 text-on-primary-container/70 opacity-0 transition-opacity hover:bg-on-primary/10 hover:text-on-primary-container group-hover:opacity-100"
                aria-label="Chỉnh sửa tin nhắn"
              >
                <Pencil size={12} />
              </button>
            )}
          </div>
          <div className="mt-0.5 flex size-10 shrink-0 items-center justify-center self-start rounded-full border border-outline-variant bg-surface-container-high">
            <User size={20} className="text-on-surface-variant" aria-hidden />
          </div>
        </>
      )}

      {message.role === "assistant" && (
        <>
          <div className="relative mt-0.5 shrink-0 self-start">
            <div className="flex size-10 items-center justify-center rounded-full bg-primary text-on-primary shadow-[0_0_15px_rgba(0,63,177,0.4)]">
              <Bot className="size-5" strokeWidth={1.75} aria-hidden />
            </div>
            <span
              className="pointer-events-none absolute right-0 bottom-0 z-[1] size-3 rounded-full border-[2.5px] border-[var(--color-surface)] bg-[var(--color-secondary)] shadow-sm ring-1 ring-black/5"
              aria-hidden
            />
          </div>

          <div className="flex min-w-0 flex-1 flex-col gap-4">
            {showThinkingPanel && (
              <CollapsibleThinking
                steps={thinkingSteps}
                phase={agentPhase}
                activeToolName={runningToolName}
              />
            )}

            <div
              className={`flex flex-col gap-4 rounded-2xl border border-outline-variant/25 bg-surface-container-lowest/90 p-5 font-body-md leading-relaxed text-on-surface shadow-[0_6px_24px_rgba(15,28,73,0.06),0_1px_0_rgba(255,255,255,0.65)_inset] ring-1 ring-white/40 backdrop-blur-md ${
                isStreaming ? "min-h-[3rem]" : ""
              }`}
            >
              <div className="markdown-body min-w-0 max-w-none text-body-md [&_blockquote]:border-l-2 [&_blockquote]:border-outline-variant [&_blockquote]:pl-3 [&_h1]:text-base [&_h2]:text-sm [&_h3]:text-sm [&_li]:my-1 marker:text-on-surface-variant [&_ol]:my-2 [&_ol]:list-decimal [&_ol]:pl-6 [&_p]:my-2 [&_p]:first:mt-0 [&_p]:text-on-surface [&_pre]:max-w-full [&_strong]:font-semibold [&_strong]:text-on-surface [&_ul]:my-2 [&_ul]:list-disc [&_ul]:space-y-2 [&_ul]:pl-6 [&_ul]:text-on-surface-variant">
                {isStreaming ? (
                  message.content ? (
                    <p className="whitespace-pre-wrap">
                      {message.content}
                      <span
                        className="ml-0.5 inline-block h-4 w-0.5 animate-pulse rounded-sm bg-primary align-middle shadow-[0_0_8px_rgba(0,63,177,0.8)]"
                        aria-hidden
                      />
                    </p>
                  ) : (
                    <div
                      className="flex items-center gap-2 py-1 font-legal-sm text-on-surface-variant"
                      aria-busy="true"
                    >
                      <span className="size-1.5 animate-pulse rounded-full bg-primary" />
                      <span className="size-1.5 animate-pulse rounded-full bg-primary/70 [animation-delay:120ms]" />
                      <span className="size-1.5 animate-pulse rounded-full bg-primary/40 [animation-delay:240ms]" />
                      <span>Đang chuẩn bị phản hồi…</span>
                    </div>
                  )
                ) : (
                  <ReactMarkdown
                    components={{
                      code: ({ inline, children, ...props }: ComponentProps<"code"> & { inline?: boolean }) =>
                        inline ? (
                          <code
                            className="rounded bg-surface-container-high px-1 py-0.5 text-sm font-mono text-on-surface"
                            {...props}
                          >
                            {children}
                          </code>
                        ) : (
                          <code
                            className="block overflow-x-auto rounded-lg bg-surface-container-lowest p-4 text-sm font-mono text-on-surface-variant"
                            {...props}
                          >
                            {children}
                          </code>
                        ),
                      pre: ({ children }) => <>{children}</>,
                      strong: ({ children, ..._rest }) => {
                        const text = typeof children === "string" ? children : "";
                        if (isCitationText(text)) {
                          const source = findSourceForCitation(text);
                          const isOpen = activeCitation === text;
                          return (
                            <Popover
                              open={isOpen}
                              onOpenChange={(open) => {
                                if (!open) setActiveCitation(null);
                                // position is set in handleCitationToggle on click
                              }}
                            >
                              <PopoverTrigger
                                ref={(el) => {
                                  if (el) citationRefs.current.set(text, el);
                                  else citationRefs.current.delete(text);
                                }}
                                onClick={() => handleCitationToggle(text)}
                                className="inline cursor-pointer font-semibold text-primary hover:underline focus:outline-none focus-visible:underline"
                              >
                                {children}
                              </PopoverTrigger>
                              <PopoverContent
                                side={citationSide}
                                align="center"
                                sideOffset={6}
                                className="w-64 p-0"
                                role="tooltip"
                                aria-label={`Chi tiết căn cứ pháp lý: ${source?.title ?? text}`}
                              >
                                <div className="flex flex-col">
                                  <div className="flex items-start gap-2 border-b border-outline-variant/30 px-3 py-2.5">
                                    <FileText className="mt-0.5 size-4 shrink-0 text-primary" />
                                    <span className="text-xs font-medium leading-relaxed text-on-surface">
                                      {source?.title ?? text}
                                    </span>
                                  </div>
                                  <div className="flex items-center gap-2 px-3 py-2">
                                    <BookOpen className="size-3.5 shrink-0 text-on-surface-variant" />
                                    <span className="text-[11px] text-on-surface-variant">
                                      Căn cứ pháp lý
                                    </span>
                                  </div>
                                  {source && (
                                    <Link
                                      href={source.url}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="inline-flex items-center gap-1.5 border-t border-outline-variant/20 px-3 py-2.5 text-xs font-medium text-primary transition-colors hover:bg-primary/5"
                                    >
                                      <ExternalLink className="size-3.5" />
                                      Mở văn bản gốc
                                    </Link>
                                  )}
                                </div>
                              </PopoverContent>
                            </Popover>
                          );
                        }
                        return (
                          <strong className="font-semibold text-primary">
                            {children}
                          </strong>
                        );
                      },
                    }}
                  >
                    {assistantMarkdownBody}
                  </ReactMarkdown>
                )}
              </div>
            </div>

            {message.id !== "streaming" && assistantSources.length > 0 && (
              <div className="mt-1 flex min-w-0 flex-col gap-2">
                <span className="font-label-caps text-label-caps text-on-surface-variant">
                  Căn cứ pháp lý:
                </span>
                <div className="flex min-w-0 flex-wrap gap-2">
                  {assistantSources.map((src, i) => {
                    const Icon = i % 2 === 0 ? BookOpen : Gavel;
                    return (
                      <div
                        key={`${src.url}-${i}`}
                        className="flex min-w-0 max-w-full items-center gap-1"
                      >
                        <button
                          type="button"
                          onClick={() => setPreviewSource(src)}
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
                {previewSource ? (
                  <SourcePreviewDialog
                    source={previewSource}
                    open
                    onOpenChange={(open) => {
                      if (!open) setPreviewSource(null);
                    }}
                  />
                ) : null}
              </div>
            )}

            {message.id !== "streaming" && (
              <FeedbackButtons
                messageId={message.id}
                currentFeedback={message.feedback}
                feedbackText={feedbackText}
                copyText={assistantMarkdownBody}
                onSubmit={onFeedback}
                onTextChange={onFeedbackTextChange}
              />
            )}
          </div>
        </>
      )}
    </div>
  );
}
