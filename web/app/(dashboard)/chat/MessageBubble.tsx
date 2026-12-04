"use client";

import { useCallback, useRef, useState, type ComponentProps } from "react";
import ReactMarkdown from "react-markdown";
import { Pencil, Scale, BookOpen, ExternalLink, FileText } from "lucide-react";

import type { Message, StreamStatus, AgentStreamPhase } from "@/lib/api/types";
import { parseSources, sourceHref, stripSourcesBlock } from "@/lib/chat-utils";
import type { Source } from "@/lib/chat-utils";
import type { ThinkingStep } from "./ThinkingStepsList";
import { CollapsibleThinking } from "./CollapsibleThinking";
import { FeedbackButtons } from "./FeedbackButtons";
import { SourcePreviewDialog } from "./SourcePreviewDialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Message as ChatMessage, MessageAvatar, MessageContent, MessageHeader } from "@/components/ui/message";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import {
  Attachment,
  AttachmentAction,
  AttachmentActions,
  AttachmentContent,
  AttachmentDescription,
  AttachmentMedia,
  AttachmentTitle,
  AttachmentTrigger,
} from "@/components/ui/attachment";
import Link from "next/link";

export interface MessageBubbleProps {
  message: Message;
  onFeedback: (messageId: string, value: 1 | -1 | 0, text?: string) => void;
  thinkingSteps: ThinkingStep[];
  feedbackText: string;
  onFeedbackTextChange: (text: string) => void;
  streamStatus: StreamStatus;
  agentPhase: AgentStreamPhase;
  onStartEdit?: (message: Message) => void;
}

export function MessageBubble({
  message,
  onFeedback,
  thinkingSteps,
  feedbackText,
  onFeedbackTextChange,
  streamStatus,
  agentPhase,
  onStartEdit,
}: MessageBubbleProps) {
  const [previewSource, setPreviewSource] = useState<Source | null>(null);
  const [activeCitation, setActiveCitation] = useState<string | null>(null);
  const [citationSide, setCitationSide] = useState<"bottom" | "top">("top");
  const citationRefs = useRef<Map<string, HTMLElement>>(new Map());
  const isStreaming = message.id === "streaming" && message.role === "assistant";
  const showThinkingPanel = isStreaming && streamStatus === "streaming";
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

  if (message.role === "user") {
    return (
      <ChatMessage align="end">
        <MessageContent>
          <div className="group/user flex items-center justify-end gap-1.5">
            {message.id !== "streaming" && streamStatus === "idle" && onStartEdit && (
              <button
                type="button"
                onClick={() => onStartEdit(message)}
                className="rounded-full p-1.5 text-muted-foreground opacity-0 transition-opacity hover:bg-muted hover:text-foreground focus-visible:opacity-100 group-hover/user:opacity-100"
                aria-label="Chỉnh sửa tin nhắn"
              >
                <Pencil size={14} />
              </button>
            )}
            <Bubble variant="default" align="end">
              <BubbleContent className="rounded-2xl rounded-br-md px-4 py-2.5 text-[15px] whitespace-pre-wrap">
                {message.content}
              </BubbleContent>
            </Bubble>
          </div>
        </MessageContent>
      </ChatMessage>
    );
  }

  return (
    <ChatMessage className="gap-3">
      <MessageAvatar className="hidden size-8 self-start bg-primary text-primary-foreground sm:flex">
        <Scale className="size-4" aria-hidden />
      </MessageAvatar>
      <MessageContent className="gap-3">
        <MessageHeader className="px-0">EduLaw AI</MessageHeader>
        {showThinkingPanel && (
          <CollapsibleThinking steps={thinkingSteps} phase={agentPhase} />
        )}

        <Bubble variant="ghost" className="w-full">
          <BubbleContent className="w-full text-[15px] leading-7 text-foreground">
              <div className="markdown-body min-w-0 max-w-none text-body-md [&_blockquote]:border-l-2 [&_blockquote]:border-outline-variant [&_blockquote]:pl-3 [&_h1]:text-base [&_h2]:text-sm [&_h3]:text-sm [&_li]:my-1 marker:text-on-surface-variant [&_ol]:my-2 [&_ol]:list-decimal [&_ol]:pl-6 [&_p]:my-2 [&_p]:first:mt-0 [&_p]:text-on-surface [&_pre]:max-w-full [&_strong]:font-semibold [&_strong]:text-on-surface [&_ul]:my-2 [&_ul]:list-disc [&_ul]:space-y-2 [&_ul]:pl-6 [&_ul]:text-on-surface-variant">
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
                      a: ({ href, children }) => (
                        <a
                          href={href ? sourceHref(href) : undefined}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-primary underline underline-offset-2"
                        >
                          {children}
                        </a>
                      ),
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
                                      href={sourceHref(source.url)}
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
              </div>
          </BubbleContent>
        </Bubble>

        {message.id !== "streaming" && assistantSources.length > 0 && (
          <section className="flex min-w-0 flex-col gap-2" aria-label="Căn cứ pháp lý">
            <span className="text-xs font-medium text-muted-foreground">
              Căn cứ pháp lý · {assistantSources.length}
            </span>
            <div className="grid min-w-0 grid-cols-1 gap-2 md:grid-cols-2">
              {assistantSources.map((src, i) => (
                <Attachment key={`${src.url}-${i}`} size="sm" className="w-full">
                  <AttachmentMedia className="bg-primary/10 text-primary">
                    <BookOpen aria-hidden />
                  </AttachmentMedia>
                  <AttachmentContent>
                    <AttachmentTitle className="block truncate">{src.title}</AttachmentTitle>
                    <AttachmentDescription>Xem trích đoạn</AttachmentDescription>
                  </AttachmentContent>
                  <AttachmentActions>
                    <AttachmentAction
                      render={<a href={sourceHref(src.url)} target="_blank" rel="noopener noreferrer" />}
                      nativeButton={false}
                      aria-label={`Mở “${src.title}” trong tab mới`}
                    >
                      <ExternalLink aria-hidden />
                    </AttachmentAction>
                  </AttachmentActions>
                  <AttachmentTrigger
                    onClick={() => setPreviewSource(src)}
                    aria-label={`Xem trích đoạn “${src.title}”`}
                  />
                </Attachment>
              ))}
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
          </section>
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
      </MessageContent>
    </ChatMessage>
  );
}
