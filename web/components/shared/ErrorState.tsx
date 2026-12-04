"use client";

interface ErrorStateProps {
  message: string;
  onRetry: () => void;
  colSpan?: number;
}

export function ErrorState({ message, onRetry, colSpan = 5 }: ErrorStateProps) {
  return (
    <tr>
      <td colSpan={colSpan} className="px-4 py-12 text-center">
        <p className="text-sm text-destructive">{message}</p>
        <button
          onClick={onRetry}
          className="mt-3 rounded-md bg-primary-container px-4 py-1.5 text-sm font-medium text-on-primary-container hover:bg-primary-container/90"
        >
          Retry
        </button>
      </td>
    </tr>
  );
}