/* ------------------------------------------------------------------ */
/*  Shared API types                                                    */
/* ------------------------------------------------------------------ */

/** A chat conversation session */
export interface Session {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

/** A single message within a session */
export interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  feedback: number | null;
  /** Optional comment when user submits thumbs up/down text */
  feedback_text?: string | null;
  created_at: string;
}

/** SSE streaming lifecycle status */
export type StreamStatus = "idle" | "streaming" | "error";

/**
 * High-level agent UX phase (driven by SSE `ping.stage`, `tool_call`, and first `token`).
 */
export type AgentStreamPhase =
  | "idle"
  | "connecting"
  | "routing"
  | "agent"
  | "tool"
  | "generating";

/** A single parsed SSE event from the streaming endpoint */
export interface SSEEvent {
  event: string;
  data: Record<string, unknown>;
}

/** Structured API error envelope */
export interface ApiError {
  code?: string;
  message: string;
  status?: number;
}
