"use client";

interface RoleBadgeProps {
  role: string;
}

export function RoleBadge({ role }: RoleBadgeProps) {
  const isAdm = role === "admin";
  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${
        isAdm
          ? "bg-tertiary-fixed text-on-tertiary-fixed dark:bg-tertiary-fixed-dim dark:text-on-tertiary-fixed"
          : "bg-primary-fixed text-on-primary-fixed dark:bg-primary-fixed-dim dark:text-on-primary-fixed"
      }`}
    >
      {role}
    </span>
  );
}