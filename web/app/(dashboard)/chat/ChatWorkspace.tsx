"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Send, Square, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import Toast, { ToastType } from "@/components/Toast";
import { DeleteSessionConfirmDialog } from "@/components/DeleteSessionConfirmDialog";
import { getMe } from "@/lib/admin-api";
import type {
  Session,
  Message,
  StreamStatus,
  AgentStreamPhase,
} from "@/lib/api/types";
import { parseSSEEvents } from "@/lib/chat-utils";
import { useSessionsContext } from "@/lib/sessions-context";

import { ErrorMessage } from "./ErrorMessage";
import { WelcomeScreen } from "./WelcomeScreen";
import type { ThinkingStep } from "./ThinkingStepsList";
import { MessageBubble } from "./MessageBubble";
import { ChatTopBar } from "./ChatTopBar";

interface ToastItem {
  id: number;
  message: string;
  type: ToastType;
}

const DEFAULT_SESSION_TITLE = "Cuộc trò chuyện mới";
const MAX_SESSION_TITLE_LENGTH = 60;

function buildSessionTitle(text: string) {
  const normalized = text.replace(/\s+/g, " ").trim();
  if (!normalized) return DEFAULT_SESSION_TITLE;
  if (normalized.length <= MAX_SESSION_TITLE_LENGTH) return normalized;
  return `${normalized.slice(0, MAX_SESSION_TITLE_LENGTH - 3)}...`;
}

function displayGreetingFromEmail(email: string): string {
  const local = email.split("@")[0] ?? email;
  return local
    .replace(/[._-]+/g, " ")
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(" ");
}

export function ChatWorkspace({
  routeSessionId,
}: {
  routeSessionId: string | null;
}) {
  const router = useRouter();
  const { addSession, refetch, removeSession } = useSessionsContext();

  const [currentSession, setCurrentSession] = useState<Session | null>(null);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [errorStatusCode, setErrorStatusCode] = useState<number | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [thinkingSteps, setThinkingSteps] = useState<ThinkingStep[]>([]);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [feedbackTextMap, setFeedbackTextMap] = useState<Record<string, string>>(
    {}
  );
  const [greetingName, setGreetingName] = useState<string | null>(null);
  const [deleteSessionDialogOpen, setDeleteSessionDialogOpen] = useState(false);

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [streamStatus, setStreamStatus] = useState<StreamStatus>("idle");
  const [agentPhase, setAgentPhase] = useState<AgentStreamPhase>("idle");

  const dropStreamingBubble = useCallback(() => {
    setMessages((prev) =>
      prev.filter((m) => !(m.role === "assistant" && m.id === "streaming"))
    );
  }, []);

  const applyLoadedMessages = useCallback((loaded: Message[]) => {
    setMessages(loaded);
    setFeedbackTextMap(
      Object.fromEntries(
        loaded
          .filter((m) => m.feedback_text?.trim())
          .map((m) => [m.id, m.feedback_text!.trim()])
      )
    );
  }, []);

  const accumulatedRef = useRef("");
  const abortRef = useRef<AbortController | null>(null);
  /** Scroll only this region — never call scrollIntoView (would also scroll document → double scroll / gap). */
  const messagesScrollRef = useRef<HTMLDivElement>(null);
  const toastIdRef = useRef(0);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const activeToolCallIdRef = useRef<string | null>(null);
  const sendInFlightRef = useRef(false);

  function autoResize() {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = textareaRef.current.scrollHeight + "px";
    }
  }

  const addToast = useCallback((message: string, type: ToastType = "info") => {
    const id = ++toastIdRef.current;
    setToasts((prev) => [...prev, { id, message, type }]);
  }, []);

  const removeToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const scrollToBottom = useCallback(() => {
    const el = messagesScrollRef.current;
    if (!el) return;
    requestAnimationFrame(() => {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  useEffect(() => {
    let cancelled = false;
    getMe()
      .then((d) => {
        if (cancelled || !d.email) return;
        setGreetingName(displayGreetingFromEmail(d.email));
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  async function loadSessionMessages(
    sessionId: string,
    options: { showErrorToast?: boolean } = {}
  ) {
    const { showErrorToast = true } = options;
    try {
      const res = await fetch(
        `/api/proxy/api/sessions/${encodeURIComponent(sessionId)}/messages`,
        { credentials: "include" }
      );
      if (!res.ok) {
        if (res.status === 401) {
          window.location.href = "/login";
          return null;
        }
        if (showErrorToast) addToast("Không tải được tin nhắn", "error");
        return null;
      }
      const loadedMessages: Message[] = await res.json();
      applyLoadedMessages(loadedMessages);
      return loadedMessages;
    } catch (err) {
      console.error("[chat] Failed to load messages:", err);
      if (showErrorToast) addToast("Không tải được tin nhắn", "error");
      return null;
    }
  }

  useEffect(() => {
    if (!routeSessionId) {
      abortRef.current?.abort();
      setCurrentSession(null);
      setMessages([]);
      setThinkingSteps([]);
      activeToolCallIdRef.current = null;
      setStreamError(null);
      setErrorStatusCode(null);
      setStreamStatus("idle");
      setAgentPhase("idle");
      return;
    }

    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(
          `/api/proxy/api/sessions/${encodeURIComponent(routeSessionId)}`,
          { credentials: "include" }
        );
        if (!res.ok) {
          router.replace("/chat");
          return;
        }
        const session: Session = await res.json();
        if (cancelled) return;
        abortRef.current?.abort();
        setCurrentSession(session);
        setThinkingSteps([]);
        activeToolCallIdRef.current = null;
        setStreamError(null);
        setErrorStatusCode(null);
        setStreamStatus("idle");
        setAgentPhase("idle");
        setMessages([]);
        const msgRes = await fetch(
          `/api/proxy/api/sessions/${encodeURIComponent(routeSessionId)}/messages`,
          { credentials: "include" }
        );
        if (!msgRes.ok) {
          if (msgRes.status === 401) {
            window.location.href = "/login";
            return;
          }
          addToast("Không tải được tin nhắn", "error");
          return;
        }
        const loaded: Message[] = await msgRes.json();
        if (!cancelled) applyLoadedMessages(loaded);
      } catch {
        if (!cancelled) router.replace("/chat");
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [routeSessionId, router, addToast, applyLoadedMessages]);

  async function createSessionWithTitle(title: string) {
    try {
      const res = await fetch("/api/proxy/api/sessions/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ title: title || DEFAULT_SESSION_TITLE }),
      });
      if (!res.ok) {
        if (res.status === 401) {
          window.location.href = "/login";
        }
        return null;
      }
      const session: Session = await res.json();
      addSession(session);
      return session;
    } catch (err) {
      console.error("[chat] Failed to create session:", err);
      return null;
    }
  }

  function startEditing(msg: Message) {
    setEditingMessageId(msg.id);
    setEditText(msg.content);
  }

  function cancelEditing() {
    setEditingMessageId(null);
    setEditText("");
  }

  async function handleFeedback(
    messageId: string,
    value: 1 | -1 | 0,
    text?: string
  ) {
    if (!currentSession) return;
    const targetMessage = messages.find((message) => message.id === messageId);
    const feedbackValue = value === 0 ? null : value;

    const sendFeedback = (id: string) => {
      const body: Record<string, unknown> = { feedback: feedbackValue };
      if (text !== undefined) {
        body.feedback_text = text.trim() || null;
      }
      return fetch(
        `/api/proxy/api/sessions/${encodeURIComponent(currentSession.id)}/messages/${encodeURIComponent(id)}/feedback`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify(body),
        }
      );
    };

    try {
      let resolvedMessageId = messageId;
      let res = await sendFeedback(resolvedMessageId);

      if (res.status === 404 && targetMessage) {
        const refreshedMessages = await loadSessionMessages(currentSession.id, {
          showErrorToast: false,
        });
        const persistedMessage = [...(refreshedMessages ?? [])]
          .reverse()
          .find(
            (message) =>
              message.role === targetMessage.role &&
              message.content === targetMessage.content
          );

        if (persistedMessage && persistedMessage.id !== resolvedMessageId) {
          resolvedMessageId = persistedMessage.id;
          res = await sendFeedback(resolvedMessageId);
        }
      }

      if (!res.ok) {
        addToast("Không cập nhật được phản hồi", "error");
        return;
      }
      const updatedMessage = (await res.json().catch(() => null)) as Message | null;
      setMessages((prev) =>
        prev.map((m) =>
          m.id === messageId || m.id === resolvedMessageId
            ? {
                ...m,
                id: updatedMessage?.id ?? resolvedMessageId,
                feedback: updatedMessage?.feedback ?? feedbackValue,
                feedback_text:
                  updatedMessage?.feedback_text ??
                  (text !== undefined ? text.trim() || null : m.feedback_text) ??
                  null,
              }
            : m
        )
      );
      setFeedbackTextMap((prev) => {
        const next = { ...prev };
        delete next[messageId];
        delete next[resolvedMessageId];
        return next;
      });
      const label = value === 0 ? "Đã xóa phản hồi" : "Cảm ơn bạn đã phản hồi!";
      addToast(label, "success");
    } catch (err) {
      console.error("[chat] Failed to update feedback:", err);
      addToast("Không cập nhật được phản hồi", "error");
    }
  }

  const executeDeleteCurrentSession = useCallback(async () => {
    const sid = routeSessionId;
    if (!sid || streamStatus !== "idle") {
      throw new Error("delete_blocked");
    }
    try {
      abortRef.current?.abort();
      abortRef.current = null;
      const res = await fetch(
        `/api/proxy/api/sessions/${encodeURIComponent(sid)}`,
        { method: "DELETE", credentials: "include" }
      );
      if (!res.ok && res.status !== 204) {
        toast.error("Không xóa được cuộc trò chuyện");
        throw new Error("delete_session_failed");
      }
      removeSession(sid);
      void refetch();
      dropStreamingBubble();
      setCurrentSession(null);
      setMessages([]);
      setThinkingSteps([]);
      activeToolCallIdRef.current = null;
      setStreamError(null);
      setErrorStatusCode(null);
      setFeedbackTextMap({});
      setEditingMessageId(null);
      setEditText("");
      setInput("");
      router.push("/chat");
      toast.success("Đã xóa cuộc trò chuyện");
    } catch (e) {
      if (e instanceof Error && e.message === "delete_blocked") {
        throw e;
      }
      console.error("[chat] delete session", e);
      if (!(e instanceof Error && e.message === "delete_session_failed")) {
        toast.error("Không xóa được cuộc trò chuyện");
      }
      throw e instanceof Error ? e : new Error("delete_session_failed");
    }
  }, [
    routeSessionId,
    streamStatus,
    removeSession,
    refetch,
    router,
    dropStreamingBubble,
  ]);

  async function regenerate() {
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (!lastUser) return;
    const userIdx = messages.indexOf(lastUser);
    setMessages((prev) => prev.slice(0, userIdx + 1));
    setInput(lastUser.content);
    setEditText("");
    setEditingMessageId(null);
    await sendMessage();
  }

  async function sendMessage(overridePrompt?: string) {
    if (editingMessageId) {
      setMessages((prev) => {
        const idx = prev.findIndex((m) => m.id === editingMessageId);
        return idx >= 0 ? prev.slice(0, idx + 1) : prev;
      });
      setEditingMessageId(null);
      setEditText("");
    }

    const resolved =
      overridePrompt !== undefined ? overridePrompt : editingMessageId ? editText : input;
    const text = resolved.trim();
    if (!text || streamStatus === "streaming") return;
    if (sendInFlightRef.current) return;

    const startedWithoutRoute = !routeSessionId;

    sendInFlightRef.current = true;
    try {
      setInput("");
      setStreamStatus("streaming");
      setStreamError(null);
      setErrorStatusCode(null);
      accumulatedRef.current = "";
      activeToolCallIdRef.current = null;
      setThinkingSteps([]);

      abortRef.current?.abort();

      let sessionId = currentSession?.id ?? routeSessionId ?? null;

      if (!sessionId) {
        const session = await createSessionWithTitle(buildSessionTitle(text));
        if (!session) {
          setStreamStatus("error");
          setStreamError(
            "Không thể bắt đầu cuộc trò chuyện mới. Vui lòng thử lại."
          );
          setErrorStatusCode(null);
          return;
        }
        sessionId = session.id;
        setCurrentSession(session);
      }

      try {
        const res = await fetch(
          `/api/proxy/api/sessions/${encodeURIComponent(sessionId!)}/messages`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
            body: JSON.stringify({ role: "user", content: text }),
          }
        );

        if (!res.ok) {
          if (res.status === 401) {
            window.location.href = "/login";
            return;
          }
          setStreamStatus("error");
          setStreamError("Không gửi được tin nhắn. Vui lòng thử lại.");
          setErrorStatusCode(res.status);
          return;
        }

        const savedMsg: Message = await res.json();
        setMessages((prev) => [
          ...prev,
          savedMsg,
          {
            id: "streaming",
            role: "assistant",
            content: "",
            feedback: null,
            created_at: new Date().toISOString(),
          },
        ]);
        setAgentPhase("connecting");
      } catch {
        setStreamStatus("error");
        setStreamError("Lỗi mạng. Vui lòng kiểm tra kết nối và thử lại.");
        setErrorStatusCode(null);
        return;
      }

      const controller = new AbortController();
      abortRef.current = controller;

      const finalizeStreamingMessage = (fallbackContent?: string) => {
        const content = accumulatedRef.current || fallbackContent || "";
        if (!content) return;
        const finalId = crypto.randomUUID();
        setMessages((prev) =>
          prev.some((msg) => msg.id === "streaming" && msg.role === "assistant")
            ? prev.map((msg) =>
                msg.id === "streaming" && msg.role === "assistant"
                  ? { ...msg, id: finalId, content }
                  : msg
              )
            : [
                ...prev,
                {
                  id: finalId,
                  role: "assistant",
                  content,
                  feedback: null,
                  created_at: new Date().toISOString(),
                },
              ]
        );
        accumulatedRef.current = "";
      };

      try {
        const res = await fetch("/api/proxy/chat/stream", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify({
            query: text,
            session_id: sessionId,
          }),
          signal: controller.signal,
        });

        if (!res.ok) {
          if (res.status === 401) {
            dropStreamingBubble();
            setAgentPhase("idle");
            window.location.href = "/login";
            return;
          }
          dropStreamingBubble();
          setAgentPhase("idle");
          setStreamStatus("error");
          setStreamError(`Lỗi máy chủ (${res.status}). Vui lòng thử lại.`);
          setErrorStatusCode(res.status);
          return;
        }

        const reader = res.body?.getReader();
        if (!reader) {
          dropStreamingBubble();
          setAgentPhase("idle");
          setStreamStatus("error");
          setStreamError("Streaming không được hỗ trợ. Vui lòng thử lại.");
          setErrorStatusCode(null);
          return;
        }

        const decoder = new TextDecoder();
        let buffer = "";
        let sawTerminalEvent = false;

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lastBlank = buffer.lastIndexOf("\n\n");
          if (lastBlank === -1) continue;

          const rawEvents = buffer.slice(0, lastBlank + 2);
          buffer = buffer.slice(lastBlank + 2);
          const events = parseSSEEvents(rawEvents);

          for (const evt of events) {
            if (evt.event === "ping") {
              const stage = evt.data.stage as string | undefined;
              if (stage === "routing" || stage === "agent") {
                setAgentPhase((p) => {
                  if (p === "generating") return p;
                  if (stage === "routing") return "routing";
                  if (stage === "agent") return "agent";
                  return p;
                });
              }
            } else if (evt.event === "token") {
              const token = (evt.data.token as string) ?? "";
              setAgentPhase("generating");
              accumulatedRef.current += token;
              setMessages((prev) => {
                const last = prev[prev.length - 1];
                if (last?.role === "assistant" && last.id === "streaming") {
                  return [
                    ...prev.slice(0, -1),
                    { ...last, content: accumulatedRef.current },
                  ];
                }
                return [
                  ...prev,
                  {
                    id: "streaming",
                    role: "assistant",
                    content: accumulatedRef.current,
                    feedback: null,
                    created_at: new Date().toISOString(),
                  },
                ];
              });
            } else if (evt.event === "done") {
              sawTerminalEvent = true;
              const doneSessionId = evt.data.session_id as string | undefined;
              if (doneSessionId && doneSessionId !== sessionId && !currentSession) {
                sessionId = doneSessionId;
                setCurrentSession({
                  id: doneSessionId,
                  title: "Cuộc trò chuyện mới",
                  created_at: new Date().toISOString(),
                  updated_at: new Date().toISOString(),
                });
                router.replace(`/chat/${doneSessionId}`);
              }
              const finalResponse = (evt.data.response as string) ?? "";
              if (finalResponse) accumulatedRef.current = finalResponse;
              finalizeStreamingMessage();
              activeToolCallIdRef.current = null;
              setThinkingSteps([]);
              setAgentPhase("idle");
              setStreamStatus("idle");
              if (startedWithoutRoute && sessionId) {
                router.replace(`/chat/${sessionId}`);
              }
              if (sessionId) {
                void loadSessionMessages(sessionId);
              }
              void refetch();
            } else if (evt.event === "error") {
              sawTerminalEvent = true;
              const errMsg = (evt.data.error as string) ?? "Lỗi truyền dữ liệu";
              setStreamError(errMsg);
              setErrorStatusCode((evt.data.status as number | null) ?? null);
              setStreamStatus("error");
              setAgentPhase("idle");
              activeToolCallIdRef.current = null;
              if (!accumulatedRef.current.trim()) {
                dropStreamingBubble();
              }
            } else if (evt.event === "tool_call") {
              const eventType = (evt.data.type as string) ?? "tool_call_start";
              const toolName =
                (evt.data.tool_name as string | undefined) ??
                (evt.data.tool as string | undefined) ??
                "";

              if (eventType === "tool_call_result") {
                const toolId = activeToolCallIdRef.current;
                const toolOutput =
                  (evt.data.output as string | undefined) ??
                  (evt.data.result as string | undefined) ??
                  "";
                setThinkingSteps((prev) => {
                  const targetId =
                    toolId ??
                    [...prev].reverse().find((step) => !step.completed_at)?.id;
                  if (!targetId) return prev;
                  return prev.map((step) =>
                    step.id === targetId
                      ? {
                          ...step,
                          output: toolOutput,
                          completed_at: new Date().toISOString(),
                        }
                      : step
                  );
                });
                setAgentPhase((p) => (p === "generating" ? p : "agent"));
                activeToolCallIdRef.current = null;
              } else {
                const toolInput =
                  (evt.data.input as string | undefined) ??
                  JSON.stringify(evt.data.args ?? {});
                const toolId =
                  (evt.data.id as string | undefined) ?? crypto.randomUUID();
                activeToolCallIdRef.current = toolId;
                setAgentPhase("tool");
                setThinkingSteps((prev) => [
                  ...prev,
                  {
                    id: toolId,
                    tool_name: toolName,
                    input: toolInput,
                    started_at: new Date().toISOString(),
                  },
                ]);
              }
            } else if (evt.event === "tool_result") {
              const toolId = (evt.data.id as string) ?? "";
              const toolOutput = (evt.data.output as string) ?? "";
              setThinkingSteps((prev) =>
                prev.map((step) =>
                  step.id === toolId
                    ? {
                        ...step,
                        output: toolOutput,
                        completed_at: new Date().toISOString(),
                      }
                    : step
                )
              );
              setAgentPhase((p) => (p === "generating" ? p : "agent"));
              activeToolCallIdRef.current = null;
            }
          }
        }

        if (!sawTerminalEvent) {
          if (accumulatedRef.current) {
            finalizeStreamingMessage();
            setThinkingSteps([]);
            setAgentPhase("idle");
            setStreamStatus("idle");
            if (startedWithoutRoute && sessionId) {
              router.replace(`/chat/${sessionId}`);
            }
            if (sessionId) {
              void loadSessionMessages(sessionId);
            }
            void refetch();
          } else {
            dropStreamingBubble();
            setAgentPhase("idle");
            setStreamStatus("error");
            setStreamError("Kết nối đóng trước khi trợ lý trả lời.");
            setErrorStatusCode(null);
          }
        }

        abortRef.current = null;
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === "AbortError") {
          abortRef.current = null;
          if (accumulatedRef.current.trim()) {
            finalizeStreamingMessage();
          } else {
            dropStreamingBubble();
          }
          setAgentPhase("idle");
          setStreamStatus("idle");
          return;
        }
        console.error("[chat] Stream error:", err);
        if (!accumulatedRef.current.trim()) {
          dropStreamingBubble();
        }
        setAgentPhase("idle");
        setStreamStatus("error");
        setStreamError("Mất kết nối. Phản hồi một phần được hiển thị ở trên.");
        setErrorStatusCode(null);
        abortRef.current = null;
      }
    } finally {
      sendInFlightRef.current = false;
    }
  }

  const showWelcome = !routeSessionId && messages.length === 0;
  const templateDock =
    showWelcome && !editingMessageId && streamStatus !== "streaming";

  return (
    <div className="flex min-h-0 min-w-0 w-full max-w-full flex-1 basis-0 flex-col overflow-hidden bg-background">
      <ChatTopBar
        sessionTitle={
          currentSession?.title ?? (showWelcome ? "Hội thoại mới" : "Trò chuyện")
        }
        streamStatus={streamStatus}
        showDeleteSession={!!routeSessionId}
        deleteDisabled={streamStatus !== "idle"}
        onDeleteSession={() => setDeleteSessionDialogOpen(true)}
      />

      <DeleteSessionConfirmDialog
        open={deleteSessionDialogOpen}
        onOpenChange={setDeleteSessionDialogOpen}
        sessionTitle={currentSession?.title}
        onConfirm={executeDeleteCurrentSession}
      />

      <div
        ref={messagesScrollRef}
        className="surface-scroll min-h-0 min-w-0 flex-1 basis-0 overflow-y-auto overflow-x-hidden overscroll-y-contain"
      >
        {showWelcome ? (
          <WelcomeScreen
            greetingName={greetingName}
            onSuggestionClick={(prompt) => {
              void sendMessage(prompt);
            }}
          />
        ) : (
          <div className="w-full min-w-0 max-w-full space-y-6 px-4 py-6 md:px-8">
            {messages.map((msg) => (
              <MessageBubble
                key={msg.id}
                message={msg}
                onFeedback={handleFeedback}
                thinkingSteps={thinkingSteps}
                feedbackText={feedbackTextMap[msg.id] ?? ""}
                onFeedbackTextChange={(text) =>
                  setFeedbackTextMap((prev) => ({ ...prev, [msg.id]: text }))
                }
                streamStatus={streamStatus}
                agentPhase={agentPhase}
                errorStatusCode={errorStatusCode}
                streamError={streamError}
                onStartEdit={startEditing}
                isIdle={streamStatus === "idle"}
              />
            ))}

            {streamStatus === "error" && streamError && (
              <ErrorMessage statusCode={errorStatusCode} errorText={streamError} />
            )}
          </div>
        )}
      </div>

      <div className="shrink-0 border-t border-outline-variant/20 bg-surface/92 px-4 pt-3 backdrop-blur-xl supports-[backdrop-filter]:bg-surface/80 pb-[max(0.75rem,env(safe-area-inset-bottom,0px))] md:px-8 md:pt-4">
        <div className="w-full min-w-0 max-w-full">
          {templateDock ? (
            <div className="glass-card flex min-w-0 items-end gap-2 rounded-2xl border border-outline-variant/35 p-2 shadow-glass-card transition-shadow focus-within:border-primary/40 focus-within:ring-2 focus-within:ring-primary/25 sm:gap-3 sm:p-3">
              <textarea
                ref={textareaRef}
                value={input}
                onChange={(e) => {
                  setInput(e.target.value);
                  autoResize();
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void sendMessage();
                  }
                }}
                placeholder="Nhập câu hỏi hoặc yêu cầu tư vấn pháp lý…"
                rows={1}
                className="max-h-40 min-h-14 min-w-0 flex-1 resize-none border-0 bg-transparent px-1 py-2 text-body-md text-on-surface placeholder:text-on-surface-variant/55 focus:outline-none focus:ring-0 sm:min-h-[3.25rem] sm:px-2 sm:py-3"
              />
              <button
                type="button"
                onClick={() => void sendMessage()}
                disabled={!input.trim()}
                className="flex shrink-0 items-center justify-center rounded-xl bg-primary-container p-3.5 text-on-primary-container shadow-[0_0_20px_rgba(26,86,219,0.35)] transition-all hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-45 sm:rounded-2xl sm:p-4"
                aria-label="Gửi"
              >
                <Send className="size-5" aria-hidden />
              </button>
            </div>
          ) : (
            <div className="glass-card min-w-0 rounded-2xl border border-outline-variant/35 p-3 shadow-glass-card transition-[box-shadow,border-color] focus-within:border-primary/40 focus-within:ring-2 focus-within:ring-primary/25 sm:p-3.5">
              <textarea
                ref={textareaRef}
                value={editingMessageId ? editText : input}
                onChange={(e) => {
                  if (!editingMessageId) {
                    setInput(e.target.value);
                    autoResize();
                  } else {
                    setEditText(e.target.value);
                  }
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void sendMessage();
                  }
                }}
                placeholder="Hỏi về văn bản pháp luật giáo dục Việt Nam…"
                disabled={streamStatus === "streaming"}
                rows={1}
                className={`min-h-11 w-full max-h-[min(200px,40vh)] resize-none overflow-y-auto rounded-xl border-0 bg-transparent px-1 py-2 text-body-md text-on-surface placeholder:text-on-surface-variant/55 focus:outline-none focus:ring-0 disabled:cursor-not-allowed disabled:opacity-55 sm:px-3 sm:py-2.5 ${
                  streamStatus === "idle" && messages.length > 0 ? "shadow-none" : ""
                }`}
              />
              <div className="mt-2 flex flex-wrap items-center justify-end gap-2 border-t border-outline-variant/15 pt-2 sm:flex-nowrap">
                {editingMessageId ? (
                  <button
                    type="button"
                    onClick={cancelEditing}
                    className="min-h-11 rounded-xl border border-outline-variant bg-surface-container-high px-4 py-2 text-legal-sm font-medium text-on-surface transition-colors hover:bg-surface-container-highest"
                  >
                    Hủy
                  </button>
                ) : streamStatus === "streaming" ? (
                  <button
                    type="button"
                    onClick={() => abortRef.current?.abort()}
                    className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl border border-error/35 bg-error-container/25 px-4 py-2 text-legal-sm font-semibold text-error transition-colors hover:bg-error-container/40"
                    aria-label="Dừng truyền"
                  >
                    <Square className="size-3.5" aria-hidden />
                    Dừng
                  </button>
                ) : streamStatus === "idle" && messages.length > 0 ? (
                  <div className="flex flex-wrap justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => void regenerate()}
                      className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl border border-outline-variant bg-surface-container-high px-4 py-2 text-legal-sm font-medium text-on-surface transition-colors hover:bg-surface-container-highest"
                    >
                      <RotateCcw className="size-3.5" aria-hidden />
                      Tạo lại
                    </button>
                    <button
                      type="button"
                      onClick={() => void sendMessage()}
                      disabled={!input.trim()}
                      className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl bg-primary-container px-5 py-2 text-legal-sm font-semibold text-on-primary-container shadow-[0_0_18px_rgba(26,86,219,0.28)] transition-all hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <Send className="size-3.5" aria-hidden />
                      Gửi
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => void sendMessage()}
                    disabled={!input.trim()}
                    className="inline-flex min-h-11 items-center justify-center gap-1.5 rounded-xl bg-primary-container px-5 py-2 text-legal-sm font-semibold text-on-primary-container shadow-[0_0_18px_rgba(26,86,219,0.28)] transition-all hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Send className="size-3.5" aria-hidden />
                    Gửi
                  </button>
                )}
              </div>
            </div>
          )}
          <p className="mt-2.5 px-1 text-center text-legal-sm text-on-surface-variant/65 md:mt-3">
            {templateDock
              ? "EduLaw AI có thể đưa ra thông tin chưa hoàn toàn chính xác. Vui lòng kiểm chứng lại với văn bản quy phạm pháp luật gốc."
              : "AI có thể sai — hãy xác minh thông tin quan trọng."}
          </p>
        </div>
      </div>

      <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2">
        {toasts.map((toast) => (
          <Toast
            key={toast.id}
            message={toast.message}
            type={toast.type}
            onClose={() => removeToast(toast.id)}
          />
        ))}
      </div>
    </div>
  );
}
