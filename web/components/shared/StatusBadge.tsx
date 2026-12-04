"use client";

interface StatusBadgeProps {
  active: boolean;
}

export function StatusBadge({ active }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
        active
          ? "bg-secondary-container text-on-secondary-container dark:bg-secondary-container/60 dark:text-on-secondary-container"
          : "bg-surface-container text-on-surface-variant dark:bg-surface-container dark:text-on-surface-variant/70"
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          active ? "bg-secondary" : "bg-outline-variant"
        }`}
      />
      {active ? "Active" : "Inactive"}
    </span>
  );
}