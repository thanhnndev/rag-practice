"use client";

interface JsonBlockProps {
  data: unknown;
  maxHeight?: string;
  className?: string;
}

export function JsonBlock({ data, maxHeight = "24rem", className }: JsonBlockProps) {
  if (data === null || data === undefined) {
    return <span className="text-muted-foreground">—</span>;
  }

  let formatted: string;
  try {
    formatted = JSON.stringify(data, null, 2);
  } catch {
    // Handles circular references
    return (
      <pre
        className={`rounded-lg border border-outline-variant/60 bg-surface-container-low p-3 text-xs font-mono text-[var(--color-error)] ${className ?? ""}`}
        style={{ maxHeight, overflow: "auto" }}
      >
        Invalid JSON
      </pre>
    );
  }

  return (
    <pre
      className={`rounded-lg border border-outline-variant/60 bg-surface-container-low p-3 text-xs font-mono text-foreground shadow-glass-card ${className ?? ""}`}
      style={{ maxHeight, overflow: "auto" }}
    >
      {formatted}
    </pre>
  );
}
