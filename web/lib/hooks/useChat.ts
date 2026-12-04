import { useState, useEffect, useCallback, useRef } from "react";
import type { Message, StreamStatus, ApiError } from "@/lib/api/types";

const PROXY_BASE = "/api/proxy/api";

async function proxyFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${PROXY_BASE}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}: ${path}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

/* ------------------------------------------------------------------ */
/*  Return type                                                         */
/* ------------------------------------------------------------------ */

export interface UseChatReturn {
  /** All messages in the current session */
  messages: Message[];
  /** Current SSE streaming lifecycle status */
  streamStatus: StreamStatus;
  /** Error from the last streaming or REST operation */
  error: ApiError | null;
  /** Send a message and stream the assistant's response */
  sendMessage: (text: string, sessionId?: string) => Promise<void>;
  /** Abort any in-flight streaming request */
  stop: () => void;
  /** Clear the current error */
  clearError: () => void;
  /** Load messages for an existing session */
  loadMessages: (sessionId: string) => Promise<void>;
  /** Load all sessions */
  loadSessions: () => Promise<void>;
  /** Create a new session and return it */
  createSession: () => Promise<{ id: string }>;
  /** Delete a session by id */
  deleteSession: (sessionId: string) => Promise<void>;
  /** Update feedback score on a message */
  updateFeedback: (messageId: string, feedback: number, sessionId?: string) => Promise<void>;
}

/* ------------------------------------------------------------------ */
/*  Helpers                                                             */
/* ------------------------------------------------------------------ */

/**
 * Parse the SSE stream from a fetch Response body.
 *
 * The backend sends events in SSE format:
 *   event: <type>\n
 *   data: <JSON>\n\n
 *
 * @param reader  - The ReadableStream reader from fetch response.body
 * @param signal - AbortSignal to stop parsing
 * @param onToken  - called for each 'token' event
 * @param onDone   - called when 'done' is received
 * @param onError  - called for 'error' events
 */
async function parseSSEStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  signal: AbortSignal,
  onToken: (text: string) => void,
  onDone: (final: { id: string; content: string }) => void,
  onError: (err: ApiError) => void
): Promise<void> {
  const decoder = new TextDecoder();
  // Accumulate raw bytes until we have at least one complete SSE record
  // (delimited by "\n\n").  Keep a hard upper bound to prevent unbounded
  // growth from a malformed server that never emits the trailing "\n\n".
  let buffer = "";
  const MAX_BUFFER_SIZE = 1024 * 1024; // 1 MB — well beyond any realistic SSE event

  while (true) {
    if (signal.aborted) break;

    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    // Guard against pathological input (no newlines at all).
    if (buffer.length > MAX_BUFFER_SIZE) {
      onError({ message: "SSE buffer overflow — server response too large" });
      return;
    }

    // SSE records end with "\n\n". Process all complete records and keep
    // only the trailing fragment for the next network chunk.
    const separator = "\n\n";
    let sepIdx = buffer.indexOf(separator);

    while (sepIdx !== -1) {
      const record = buffer.slice(0, sepIdx);
      buffer = buffer.slice(sepIdx + separator.length);

      let eventType = "message";
      const dataLines: string[] = [];

      for (const raw of record.split("\n")) {
        const line = raw.trim();
        const colonIdx = line.indexOf(":");
        if (colonIdx === -1) continue;

        const field = line.slice(0, colonIdx).trim();
        const value = line.slice(colonIdx + 1).trim();

        if (field === "event") {
          eventType = value;
        } else if (field === "data") {
          dataLines.push(value);
        }
      }

      const dataValue = dataLines.join("\n");
      if (!dataValue) {
        sepIdx = buffer.indexOf(separator);
        continue;
      }

      let parsed: {
        id?: string;
        token?: string;
        response?: string;
        content?: string;
        code?: string;
        message?: string;
        error?: string;
      };
      try {
        parsed = JSON.parse(dataValue);
      } catch {
        sepIdx = buffer.indexOf(separator);
        continue;
      }

      switch (eventType) {
        case "token":
          if (typeof parsed.token === "string") {
            onToken(parsed.token);
          } else if (typeof parsed.content === "string") {
            onToken(parsed.content);
          }
          break;

        case "done":
          onDone({
            id: (parsed.id as string) ?? "",
            content:
              (parsed.response as string | undefined) ??
              (parsed.content as string | undefined) ??
              "",
          });
          break;

        case "error":
          onError({
            code: parsed.code as string | undefined,
            message:
              (parsed.error as string | undefined) ??
              (parsed.message as string | undefined) ??
              "Stream error",
          });
          break;

        case "ping":
          break;

        case "tool_call":
          break;

        default:
          break;
      }

      sepIdx = buffer.indexOf(separator);
    }
  }
}

/* ------------------------------------------------------------------ */
/*  Hook                                                                */
/* ------------------------------------------------------------------ */

export function useChat(): UseChatReturn {
  const [messages, setMessages] = useState<Message[]>([]);
  const [streamStatus, setStreamStatus] = useState<StreamStatus>("idle");
  const [error, setError] = useState<ApiError | null>(null);

  /** Controller for the in-flight streaming request */
  const controllerRef = useRef<AbortController | null>(null);

  /** Accumulated assistant response text for live display */
  const assistantTextRef = useRef<string>("");

  /** ID of the assistant message currently being streamed */
  const assistantIdRef = useRef<string>("");

  /** Track the last sessionId used in sendMessage for use in updateFeedback */
  const _lastSessionIdRef = useRef<string>("");

  /* ---------------------------------------------------------------- */
  /*  stop — abort in-flight SSE request                              */
  /* ---------------------------------------------------------------- */

  const stop = useCallback(() => {
    if (controllerRef.current) {
      controllerRef.current.abort();
      controllerRef.current = null;
    }
    setStreamStatus("idle");
  }, []);

  /* ---------------------------------------------------------------- */
  /*  clearError                                                       */
  /* ---------------------------------------------------------------- */

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  /* ---------------------------------------------------------------- */
  /*  sendMessage — SSE streaming                                     */
  /* ---------------------------------------------------------------- */

  const sendMessage = useCallback(
    async (text: string, sessionId?: string): Promise<void> => {
      // Clean up any previous streaming request
      stop();

      // Reset state for new stream
      setError(null);
      setStreamStatus("streaming");
      assistantTextRef.current = "";
      assistantIdRef.current = "";

      // Add user message optimistically
      const userMsg: Message = {
        id: `temp-${Date.now()}`,
        role: "user",
        content: text,
        feedback: null,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, userMsg]);

      // Build streaming endpoint URL - use Next.js proxy for SSE
      const url = `/api/proxy/chat/stream`;
      const params = new URLSearchParams();
      if (sessionId) params.set("session_id", sessionId);
      const query = params.toString();
      const fullUrl = query ? `${url}?${query}` : url;

      // Track sessionId for use in updateFeedback
      _lastSessionIdRef.current = sessionId ?? "";

      try {
        const controller = new AbortController();
        controllerRef.current = controller;

        const response = await fetch(fullUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: text, session_id: sessionId }),
          signal: controller.signal,
          credentials: "include",
        });

        if (!response.ok) {
          const body = await response.json().catch(() => ({}));
          throw {
            code: String(response.status),
            message: (body as { message?: string }).message ?? `HTTP ${response.status}`,
            status: response.status,
          } as ApiError;
        }

        if (!response.body) {
          throw { message: "Response body is not readable (SSE)" } as ApiError;
        }

        await parseSSEStream(
          response.body.getReader(),
          controller.signal,
          // onToken — append token text to live response
          (token: string) => {
            assistantTextRef.current += token;
            setMessages((prev) => {
              const last = prev[prev.length - 1];
              if (last?.role === "assistant" && last.id === assistantIdRef.current) {
                // Update the streaming message in-place
                return [
                  ...prev.slice(0, -1),
                  { ...last, content: assistantTextRef.current },
                ];
              }
              // First token — create the assistant message
              const assistantMsg: Message = {
                id: `streaming-${Date.now()}`,
                role: "assistant",
                content: token,
                feedback: null,
                created_at: new Date().toISOString(),
              };
              assistantIdRef.current = assistantMsg.id;
              return [...prev, assistantMsg];
            });
          },
          // onDone — finalise the message
          (final) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantIdRef.current
                  ? { ...msg, id: final.id || msg.id, content: final.content }
                  : msg
              )
            );
          },
          // onError — surface SSE error event
          (err) => {
            setError(err);
            setStreamStatus("error");
          }
        );

        setStreamStatus("idle");
      } catch (err: unknown) {
        // Ignore AbortError — it's expected when stop() is called
        if (err instanceof DOMException && err.name === "AbortError") {
          setStreamStatus("idle");
          return;
        }

        const apiErr: ApiError =
          (err as { code?: string; message: string; status?: number }) ??
          { message: String(err) };
        setError(apiErr);
        setStreamStatus("error");
      } finally {
        controllerRef.current = null;
      }
    },
    [stop]
  );

  /* ---------------------------------------------------------------- */
  /*  loadMessages                                                     */
  /* ---------------------------------------------------------------- */

  const loadMessages = useCallback(async (sessionId: string): Promise<void> => {
    setError(null);
    try {
      const msgs = await proxyFetch<Message[]>(
        `/sessions/${sessionId}/messages`
      );
      setMessages(msgs);
    } catch (err) {
      setError(
        (err as ApiError) ?? { message: "Failed to load messages" }
      );
    }
  }, []);

  /* ---------------------------------------------------------------- */
  /*  loadSessions                                                      */
  /* ---------------------------------------------------------------- */

  const loadSessions = useCallback(async (): Promise<void> => {
    // Placeholder — useSessions / useApi are used for session listing
    // This is provided for convenience within the useChat context
    setError(null);
  }, []);

  /* ---------------------------------------------------------------- */
  /*  createSession                                                     */
  /* ---------------------------------------------------------------- */

  const createSession = useCallback(async (): Promise<{ id: string }> => {
    setError(null);
    const session = await proxyFetch<{ id: string }>("/sessions/", {
      method: "POST",
    });
    return session;
  }, []);

  /* ---------------------------------------------------------------- */
  /*  deleteSession                                                     */
  /* ---------------------------------------------------------------- */

  const deleteSession = useCallback(
    async (sessionId: string): Promise<void> => {
      setError(null);
      await proxyFetch<void>(`/sessions/${sessionId}`, { method: "DELETE" });
    },
    []
  );

  /* ---------------------------------------------------------------- */
  /*  updateFeedback                                                   */
  /* ---------------------------------------------------------------- */

  const updateFeedback = useCallback(
    async (messageId: string, feedback: number, sessionId?: string): Promise<void> => {
      // Primary: use the sessionId passed explicitly by the caller (preferred).
      // Fallback: use _lastSessionIdRef for cases where the caller doesn't track it.
      const sid = sessionId ?? _lastSessionIdRef.current;
      if (!sid) return;

      await proxyFetch(
        `/sessions/${encodeURIComponent(sid)}/messages/${encodeURIComponent(messageId)}/feedback`,
        { method: "PATCH", body: JSON.stringify({ feedback }) }
      ).catch(() => {
        // Swallow error to avoid breaking UI on feedback failure
      });
    },
    []
  );

  /* ---------------------------------------------------------------- */
  /*  Cleanup on unmount                                               */
  /* ---------------------------------------------------------------- */

  useEffect(() => {
    return () => {
      stop();
    };
  }, [stop]);

  return {
    messages,
    streamStatus,
    error,
    sendMessage,
    stop,
    clearError,
    loadMessages,
    loadSessions,
    createSession,
    deleteSession,
    updateFeedback,
  };
}
