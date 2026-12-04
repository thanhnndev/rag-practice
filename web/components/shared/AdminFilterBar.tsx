"use client";

import { Search, X } from "lucide-react";
import { type ReactNode } from "react";

interface AdminFilterBarProps {
  search: string;
  onSearchChange: (value: string) => void;
  searchPlaceholder?: string;
  children?: ReactNode;
  onClear?: () => void;
}

export default function AdminFilterBar({
  search,
  onSearchChange,
  searchPlaceholder = "Search...",
  children,
  onClear,
}: AdminFilterBarProps) {
  const hasActiveFilters = search.length > 0;

  const handleClear = () => {
    onSearchChange("");
    onClear?.();
  };

  return (
    <div className="glass-card rounded-2xl p-4">
      <div className="flex items-center gap-3">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-outline" />
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder={searchPlaceholder}
            className="admin-input w-full py-2.5 pl-9 pr-10 text-sm"
          />
          {hasActiveFilters && (
            <button
              type="button"
              onClick={handleClear}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-on-surface-variant transition-colors hover:text-on-surface"
              aria-label="Clear search"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
      {children && (
        <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-outline-variant/25 pt-3">
          {children}
        </div>
      )}
    </div>
  );
}
