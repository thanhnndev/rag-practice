/**
 * Shared UI utility functions for rag-practice.
 * Self-contained — no imports from other app files to avoid circular deps.
 */

// ---------------------------------------------------------------------------
// HTTP Method
// ---------------------------------------------------------------------------

/**
 * Returns Tailwind class names for HTTP method badge colors.
 */
export function methodColor(method: string): string {
  switch (method.toUpperCase()) {
    case "GET":
      return "bg-blue-100/20 text-blue-400";
    case "POST":
      return "bg-green-100/20 text-green-400";
    case "PUT":
      return "bg-amber-100/20 text-amber-400";
    case "DELETE":
      return "bg-red-100/20 text-red-400";
    default:
      return "bg-slate-100/20 text-slate-400";
  }
}

// ---------------------------------------------------------------------------
// HTTP Status Code
// ---------------------------------------------------------------------------

/**
 * Returns Tailwind class names for HTTP status code badge colors.
 */
export function statusColor(code: number): string {
  if (code >= 200 && code < 300) {
    return "bg-green-100/20 text-green-400";
  }
  if (code >= 400 && code < 500) {
    return "bg-amber-100/20 text-amber-400";
  }
  if (code >= 500) {
    return "bg-red-100/20 text-red-400";
  }
  return "bg-slate-100/20 text-slate-400";
}

// ---------------------------------------------------------------------------
// Duration
// ---------------------------------------------------------------------------

/**
 * Formats a duration in milliseconds.
 * - Less than 1000ms: Nms  (e.g. "42ms")
 * - 1000ms or more: X.Xs   (e.g. "1.3s")
 */
export function formatDuration(ms: number): string {
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(1)}s`;
  }
  return `${ms}ms`;
}

// ---------------------------------------------------------------------------
// ID Truncation
// ---------------------------------------------------------------------------

/**
 * Truncates an ID string to the given number of characters.
 * Defaults to 8 characters with an ellipsis suffix.
 */
export function truncateId(id: string, chars: number = 8): string {
  if (id.length <= chars) {
    return id;
  }
  return `${id.slice(0, chars)}…`;
}

// ---------------------------------------------------------------------------
// Timestamp Formatting
// ---------------------------------------------------------------------------

/**
 * Formats an ISO-8601 timestamp into a locale-aware date-time string.
 * e.g. "6/27/2025, 2:30:45 PM"
 */
export function formatTimestamp(ts: string): string {
  return new Date(ts).toLocaleString();
}