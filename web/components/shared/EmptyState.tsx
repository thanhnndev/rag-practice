"use client";

interface EmptyStateProps {
  message?: string;
  hint?: string;
  colSpan?: number;
}

export function EmptyState({ message = "No data found.", hint, colSpan = 5 }: EmptyStateProps) {
  return (
    <tr>
      <td colSpan={colSpan} className="px-4 py-12 text-center">
        <p className="text-sm text-on-surface-variant">{message}</p>
        {hint && (
          <p className="mt-1 text-xs text-muted-foreground">{hint}</p>
        )}
      </td>
    </tr>
  );
}