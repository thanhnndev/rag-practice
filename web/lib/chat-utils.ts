/**
 * Chat utility functions extracted from chat/page.tsx.
 * Pure functions — no React, no side-effects, no hooks.
 */

import { Calendar, Clock } from "lucide-react";
import type { Session, SSEEvent } from "@/lib/api/types";

/* ------------------------------------------------------------------ */
/*  SSE Parser                                                          */
/* ------------------------------------------------------------------ */

/**
 * Parse a raw SSE text chunk into an array of { event, data } objects.
 * Handles both `event:`/`data:` prefixed lines and bare `data:` lines
 * (which default to the "message" event type).
 */
export function parseSSEEvents(raw: string): SSEEvent[] {
  const events: SSEEvent[] = [];
  const chunks = raw.split("\n\n");

  for (const chunk of chunks) {
    const trimmed = chunk.trim();
    if (!trimmed) continue;

    let eventType = "message";
    let dataStr = "";

    for (const line of trimmed.split("\n")) {
      const colonIdx = line.indexOf(":");
      if (colonIdx === -1) continue;

      const field = line.slice(0, colonIdx).trim();
      const value = line.slice(colonIdx + 1).trim();

      if (field === "event") {
        eventType = value;
      } else if (field === "data") {
        dataStr = value;
      }
    }

    if (!dataStr) continue;

    try {
      events.push({ event: eventType, data: JSON.parse(dataStr) });
    } catch {
      events.push({ event: "error", data: { error: "Invalid SSE data" } });
    }
  }

  return events;
}

/* ------------------------------------------------------------------ */
/*  Source citation parser                                             */
/* ------------------------------------------------------------------ */

/** A single source citation extracted from markdown content */
export interface Source {
  title: string;
  url: string;
}

/**
 * Parse source citations from markdown text.
 * Looks for lines matching: - [Title](url)
 */
export function parseSources(content: string): Source[] {
  const sources: Source[] = [];
  const regex = /^- \[([^\]]+)]\(([^)]+)\)/gm;
  let match: RegExpExecArray | null;
  while ((match = regex.exec(content)) !== null) {
    sources.push({ title: match[1], url: match[2] });
  }
  return sources;
}

/** Id of an ingested document when the URL is one of the corpus links (served from our own database). */
export function corpusDocumentId(url: string): string | null {
  return url.match(/^https?:\/\/(?:www\.)?vbpl\.vn\/van-ban\/chi-tiet\/--([\w-]+)/i)?.[1] ?? null;
}

/** Where a cited source should open: the in-app reader for corpus documents, otherwise the URL itself. */
export function sourceHref(url: string): string {
  const id = corpusDocumentId(url);
  return id ? `/documents/${encodeURIComponent(id)}` : url;
}

/**
 * Remove trailing assistant "Nguồn tham khảo" block so prose does not duplicate SourceReferenceLink rows.
 * Matches the structure described in the legal agent system prompt (optional --- separator).
 */
export function stripSourcesBlock(content: string): string {
  let out = content;
  const withHr =
    /\r?\n---\s*\r?\n+\s*Nguồn tham khảo:\s*\r?\n[\s\S]*$/i;
  const withoutHr = /\r?\n+\s*Nguồn tham khảo:\s*\r?\n[\s\S]*$/i;
  if (withHr.test(out)) out = out.replace(withHr, "");
  else if (withoutHr.test(out)) out = out.replace(withoutHr, "");
  return out.replace(/\s+$/, "");
}

/* ------------------------------------------------------------------ */
/*  Session date grouping                                              */
/* ------------------------------------------------------------------ */

/** Buckets used by groupByDate */
export type DateGroupKey = "today" | "yesterday" | "last7days" | "older";

/** A date-grouped slice of sessions for sidebar rendering */
export interface DateGroup {
  key: DateGroupKey;
  label: string;
  Icon: React.ComponentType<{ size?: number; className?: string }>;
  sessions: Session[];
}

/**
 * Group sessions into Today / Yesterday / Last 7 days / Older buckets.
 * Used by the chat sidebar to organize the session list by recency.
 */
export function groupByDate(sessions: Session[]): DateGroup[] {
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfYesterday = new Date(startOfToday);
  startOfYesterday.setDate(startOfYesterday.getDate() - 1);
  const startOfLast7Days = new Date(startOfToday);
  startOfLast7Days.setDate(startOfLast7Days.getDate() - 7);

  const groups: Record<DateGroupKey, Session[]> = {
    today: [],
    yesterday: [],
    last7days: [],
    older: [],
  };

  for (const session of sessions) {
    const updatedAt = new Date(session.updated_at);
    if (updatedAt >= startOfToday) {
      groups.today.push(session);
    } else if (updatedAt >= startOfYesterday) {
      groups.yesterday.push(session);
    } else if (updatedAt >= startOfLast7Days) {
      groups.last7days.push(session);
    } else {
      groups.older.push(session);
    }
  }

  const result: DateGroup[] = [];
  if (groups.today.length > 0) {
    result.push({ key: "today", label: "Hôm nay", Icon: Calendar, sessions: groups.today });
  }
  if (groups.yesterday.length > 0) {
    result.push({ key: "yesterday", label: "Hôm qua", Icon: Calendar, sessions: groups.yesterday });
  }
  if (groups.last7days.length > 0) {
    result.push({ key: "last7days", label: "7 ngày qua", Icon: Clock, sessions: groups.last7days });
  }
  if (groups.older.length > 0) {
    result.push({ key: "older", label: "Cũ hơn", Icon: Clock, sessions: groups.older });
  }
  return result;
}
