"use client";

import { MessageSquare, Trash2 } from "lucide-react";

import type { Session } from "@/lib/api/types";
import { groupByDate } from "@/lib/chat-utils";

/* ------------------------------------------------------------------ */
/*  Props                                                               */
/* ------------------------------------------------------------------ */

export interface SessionSidebarProps {
  sessions: Session[];
  currentSession: Session | null;
  onSelect: (session: Session) => void;
  onDelete: (sessionId: string) => void;
  onNew: () => void;
  isLoading: boolean;
}

/* ------------------------------------------------------------------ */
/*  Component                                                           */
/* ------------------------------------------------------------------ */

export function SessionSidebar({
  sessions,
  currentSession,
  onSelect,
  onDelete,
  onNew,
  isLoading,
}: SessionSidebarProps) {
  return (
    <>
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[var(--color-outline-variant)]/10 px-4 py-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--color-on-surface-variant)]">
          Cuộc trò chuyện
        </h2>
        <button
          type="button"
          onClick={onNew}
          className="rounded-lg bg-[var(--color-primary-container)] px-3 py-1.5 text-xs font-semibold text-[var(--color-on-primary-container)] shadow-ai-glow transition-all duration-200 hover:bg-[var(--color-inverse-primary)] min-h-[44px]"
        >
          + Mới
        </button>
      </div>

      {/* Session list */}
      <div className="overflow-y-auto" style={{ height: "calc(100% - 49px)" }}>
        {isLoading ? (
          <p className="px-4 py-6 text-center text-sm text-[var(--color-on-surface-variant)]">
            Đang tải...
          </p>
        ) : sessions.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-4 py-6 text-center text-sm text-[var(--color-on-surface-variant)]">
            <MessageSquare size={24} className="text-[var(--color-primary)]" />
            <p>Chưa có cuộc trò chuyện nào</p>
          </div>
        ) : (
          <div className="space-y-1 px-2 py-1">
            {groupByDate(sessions).map((group) => (
              <div key={group.key}>
                {/* Group header */}
                <div className="flex items-center gap-1.5 px-2 py-2">
                  <group.Icon size={12} className="text-[var(--color-on-surface-variant)]" />
                  <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-on-surface-variant)]">
                    {group.label}
                  </span>
                </div>
                {/* Session items */}
                <ul className="space-y-0.5">
                  {group.sessions.map((s) => {
                    const isActive = currentSession?.id === s.id;
                    return (
                      <li
                        key={s.id}
                        className={`group flex cursor-pointer items-center justify-between rounded-lg px-3 py-2 text-sm transition-all duration-200 min-h-[44px] ${
                          isActive
                            ? "bg-[var(--color-primary)]/10 text-[var(--color-primary)]"
                            : "text-[var(--color-on-surface)] hover:bg-[var(--color-surface-container-highest)]/50 hover:text-[var(--color-on-surface)]"
                        }`}
                        onClick={() => onSelect(s)}
                      >
                        <span className="flex items-center gap-2 truncate text-sm">
                          <MessageSquare size={14} className="shrink-0 opacity-60" />
                          <span className="truncate">{s.title}</span>
                        </span>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            onDelete(s.id);
                          }}
                          className={`ml-2 rounded p-1.5 transition-colors min-h-[44px] ${
                            isActive
                              ? "text-[var(--color-primary)]/70 hover:text-[var(--color-error)]"
                              : "hidden text-[var(--color-on-surface-variant)]/60 group-hover:block hover:text-[var(--color-error)]"
                          }`}
                          aria-label={`Xóa ${s.title}`}
                        >
                          <Trash2 size={14} />
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
