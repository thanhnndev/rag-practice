"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  MessageSquare,
  Users,
  Key,
  FileText,
  BarChart3,
  Activity,
  RefreshCw,
  GraduationCap,
  MessageCircle,
  ScrollText,
  Menu,
  User,
  LogOut,
  X,
  LayoutDashboard,
  History,
  MessageSquarePlus,
  Trash2,
} from "lucide-react";
import { getMe } from "@/lib/admin-api";
import { apiLogout } from "@/lib/api/client";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetClose,
} from "@/components/ui/sheet";
import { DeleteSessionConfirmDialog } from "@/components/DeleteSessionConfirmDialog";
import { useSessionsContext } from "@/lib/sessions-context";
import { toast } from "sonner";

// ---------------------------------------------------------------------------
// Nav item definitions
// ---------------------------------------------------------------------------

const NAV_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  "/chat": MessageSquare,
  "/admin": LayoutDashboard,
  "/admin/users": Users,
  "/admin/keys": Key,
  "/admin/audit": FileText,
  "/admin/metrics": BarChart3,
  "/admin/tracing": Activity,
  "/admin/pipeline": RefreshCw,
  "/admin/sessions": MessageSquare,
  "/admin/feedback": MessageCircle,
  "/admin/logs": ScrollText,
  "/admin/evaluation": GraduationCap,
};

interface NavItem {
  href: string;
  label: string;
  iconKey: string;
  adminOnly: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/chat", label: "Trò chuyện", iconKey: "/chat", adminOnly: false },
  { href: "/admin", label: "Bảng điều khiển", iconKey: "/admin", adminOnly: true },
  { href: "/admin/users", label: "Người dùng", iconKey: "/admin/users", adminOnly: true },
  { href: "/admin/keys", label: "Khóa API", iconKey: "/admin/keys", adminOnly: true },
  { href: "/admin/sessions", label: "Phiên chat", iconKey: "/admin/sessions", adminOnly: true },
  { href: "/admin/audit", label: "Nhật ký kiểm tra", iconKey: "/admin/audit", adminOnly: true },
  { href: "/admin/feedback", label: "Phản hồi", iconKey: "/admin/feedback", adminOnly: true },
  { href: "/admin/logs", label: "Nhật ký ứng dụng", iconKey: "/admin/logs", adminOnly: true },
  { href: "/admin/metrics", label: "Số liệu", iconKey: "/admin/metrics", adminOnly: true },
  { href: "/admin/tracing", label: "Truy vết", iconKey: "/admin/tracing", adminOnly: true },
  { href: "/admin/evaluation", label: "Đánh giá", iconKey: "/admin/evaluation", adminOnly: true },
  { href: "/admin/pipeline", label: "Dữ liệu", iconKey: "/admin/pipeline", adminOnly: true },
];

// ---------------------------------------------------------------------------
// NavList — shared between desktop sidebar and mobile sheet
// ---------------------------------------------------------------------------

function NavList({
  items,
  role,
  onItemClick,
  hideChatNav,
  navClassName,
}: {
  items: NavItem[];
  role: string;
  onItemClick?: () => void;
  hideChatNav?: boolean;
  /** When set, nav is not flex-1 (parent supplies scroll). */
  navClassName?: string;
}) {
  const pathname = usePathname();
  const visible = items
    .filter((item) => !item.adminOnly || role === "admin")
    .filter((item) => !(hideChatNav && item.href === "/chat"));

  return (
    <nav
      className={
        navClassName ??
        "surface-scroll flex min-h-0 flex-1 overflow-y-auto px-2 py-3"
      }
    >
      <ul className="space-y-1">
        {visible.map((item) => {
          const isActive =
            item.href === "/admin"
              ? pathname === "/admin"
              : pathname === item.href ||
                pathname?.startsWith(`${item.href}/`);
          const Icon = NAV_ICONS[item.iconKey] ?? MessageSquare;
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                onClick={onItemClick}
                className={`flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-primary-container/20 text-primary-deep"
                    : "text-[var(--color-on-surface-variant)] hover:bg-surface-container-high hover:text-[var(--color-on-surface)]"
                }`}
              >
                <Icon className="h-5 w-5 shrink-0" />
                <span>{item.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

// ---------------------------------------------------------------------------
// Chat sidebar — recent threads + history (single app sidebar, no double rail)
// ---------------------------------------------------------------------------

const RECENT_COUNT = 8;

function ChatNavSection({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const router = useRouter();
  const { sessions, loading, removeSession, refetch } = useSessionsContext();
  const recent = sessions.slice(0, RECENT_COUNT);
  const isNewChat = pathname === "/chat";
  const isHistory = pathname === "/chat/history";
  const [pendingDelete, setPendingDelete] = useState<{ id: string; title: string } | null>(
    null
  );

  function openDeleteDialog(sessionId: string, title: string, evt: React.MouseEvent) {
    evt.preventDefault();
    evt.stopPropagation();
    setPendingDelete({ id: sessionId, title });
  }

  async function confirmDeleteSidebarSession() {
    if (!pendingDelete) return;
    const sessionId = pendingDelete.id;
    try {
      const res = await fetch(
        `/api/proxy/api/sessions/${encodeURIComponent(sessionId)}`,
        { method: "DELETE", credentials: "include" }
      );
      if (!res.ok && res.status !== 204) {
        toast.error("Không xóa được cuộc trò chuyện");
        throw new Error("delete_session_failed");
      }
      removeSession(sessionId);
      void refetch();
      const chatPath = `/chat/${encodeURIComponent(sessionId)}`;
      if (pathname === chatPath || pathname.startsWith(`${chatPath}/`)) {
        router.push("/chat");
      }
      toast.success("Đã xóa cuộc trò chuyện");
    } catch (e) {
      if (e instanceof Error && e.message === "delete_session_failed") {
        throw e;
      }
      console.error("[ChatNavSection] delete session failed", e);
      toast.error("Không xóa được cuộc trò chuyện");
      throw e instanceof Error ? e : new Error("delete_session_failed");
    }
  }

  return (
    <div className="border-b border-outline-variant/25 px-2 pb-3 pt-1">
      <Link
        href="/chat"
        onClick={onNavigate}
        className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
          isNewChat
            ? "border-l-[3px] border-primary-deep bg-primary-deep/10 text-primary-deep"
            : "text-[var(--color-on-surface-variant)] hover:bg-surface-container-high hover:text-[var(--color-on-surface)]"
        }`}
      >
        <MessageSquarePlus className="h-5 w-5 shrink-0" />
        Hội thoại mới
      </Link>

      <p className="mt-3 px-3 text-[10px] font-semibold uppercase tracking-wider text-[var(--color-on-surface-variant)]">
        Gần đây
      </p>
      <div className="mt-1 max-h-[220px] space-y-0.5 overflow-y-auto pr-1 surface-scroll">
        {loading ? (
          <p className="px-3 py-2 text-xs text-[var(--color-on-surface-variant)]">
            Đang tải…
          </p>
        ) : recent.length === 0 ? (
          <p className="px-3 py-2 text-xs text-[var(--color-on-surface-variant)]/90">
            Chưa có hội thoại
          </p>
        ) : (
          recent.map((s) => {
            const href = `/chat/${encodeURIComponent(s.id)}`;
            const active = pathname === href;
            return (
              <div
                key={s.id}
                className={`flex min-h-[44px] items-center rounded-lg transition-colors ${
                  active ? "bg-primary-deep/10" : "hover:bg-surface-container-high"
                }`}
              >
                <Link
                  href={href}
                  onClick={onNavigate}
                  title={s.title}
                  className={`flex min-w-0 flex-1 items-center gap-2 px-3 py-2 text-sm transition-colors ${
                    active
                      ? "font-medium text-primary-deep"
                      : "text-[var(--color-on-surface)]"
                  }`}
                >
                  <MessageSquare className="h-4 w-4 shrink-0 opacity-60" aria-hidden />
                  <span className="truncate">{s.title}</span>
                </Link>
                <button
                  type="button"
                  onClick={(e) => openDeleteDialog(s.id, s.title, e)}
                  className="mr-1 shrink-0 rounded-lg p-2 text-[var(--color-on-surface-variant)]/70 transition-colors hover:bg-[var(--color-error)]/12 hover:text-[var(--color-error)]"
                  aria-label={`Xóa “${s.title}”`}
                >
                  <Trash2 className="h-4 w-4" aria-hidden />
                </button>
              </div>
            );
          })
        )}
      </div>

      <Link
        href="/chat/history"
        onClick={onNavigate}
        className={`mt-2 flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
          isHistory
            ? "border-l-[3px] border-primary-deep bg-primary-deep/10 text-primary-deep"
            : "text-[var(--color-on-surface-variant)] hover:bg-surface-container-high hover:text-[var(--color-on-surface)]"
        }`}
      >
        <History className="h-5 w-5 shrink-0" />
        Lịch sử tư vấn
      </Link>

      <DeleteSessionConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open) setPendingDelete(null);
        }}
        sessionTitle={pendingDelete?.title}
        onConfirm={confirmDeleteSidebarSession}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Sidebar user — pinned bottom (desktop + mobile drawer)
// ---------------------------------------------------------------------------

function SidebarUserFooter({
  email,
  role,
  userInitial,
  onLogout,
}: {
  email: string;
  role: string;
  userInitial: string;
  onLogout: () => void;
}) {
  const isAdmin = role === "admin";
  return (
    <div
      className="shrink-0 border-t border-outline-variant/30 bg-surface-container-low/50 px-3 pt-3 backdrop-blur-md supports-[backdrop-filter]:bg-surface-container-low/40"
      style={{
        paddingBottom: "max(0.75rem, env(safe-area-inset-bottom, 0px))",
      }}
    >
      <div className="flex items-center gap-3">
        <Avatar className="h-10 w-10 shrink-0 border border-outline-variant/25 shadow-sm">
          <AvatarFallback className="bg-[var(--color-primary-container)] text-sm font-semibold text-[var(--color-on-primary-container)]">
            {userInitial ? (
              userInitial
            ) : (
              <User className="h-4 w-4" aria-hidden />
            )}
          </AvatarFallback>
        </Avatar>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-[var(--color-on-surface)]" title={email}>
            {email || "—"}
          </p>
          <p className="truncate text-xs text-[var(--color-on-surface-variant)]">
            {isAdmin ? "Quản trị viên" : "Người dùng"}
          </p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="shrink-0 rounded-xl p-2.5 text-[var(--color-on-surface-variant)] transition-colors hover:bg-[var(--color-primary)]/12 hover:text-[var(--color-primary)]"
          aria-label="Đăng xuất"
        >
          <LogOut className="h-4 w-4" aria-hidden />
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Desktop sidebar
// ---------------------------------------------------------------------------

function DesktopSidebar({
  role,
  email,
  userInitial,
  onLogout,
}: {
  role: string;
  email: string;
  userInitial: string;
  onLogout: () => void;
}) {
  const pathname = usePathname();
  const isChatRoute = pathname?.startsWith("/chat") ?? false;

  return (
    <aside
      className={`glass-sidebar hidden h-full min-h-0 flex-col border-r border-outline-variant/30 md:flex ${isChatRoute ? "w-72" : "w-60"}`}
    >
      <div className="flex shrink-0 items-center gap-2 border-b border-outline-variant/30 px-4 py-3">
        <GraduationCap
          className="h-6 w-6 shrink-0 text-[var(--color-primary)]"
          strokeWidth={2}
          aria-hidden
        />
        <div className="min-w-0 leading-tight" style={{ textShadow: "0 0 8px var(--color-primary)" }}>
          <span className="block truncate text-[13px] font-semibold text-[var(--color-primary)]">
            Luật Giáo dục AI
          </span>
          <span className="block text-[10px] font-medium text-[var(--color-on-surface-variant)]">
            Tra cứu pháp lý giáo dục
          </span>
        </div>
      </div>

      <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="surface-scroll min-h-0 flex-1 overflow-x-hidden overflow-y-auto">
          {isChatRoute ? <ChatNavSection /> : null}
          <NavList
            items={NAV_ITEMS}
            role={role}
            hideChatNav={isChatRoute}
            navClassName="px-2 py-3"
          />
        </div>
        <SidebarUserFooter
          email={email}
          role={role}
          userInitial={userInitial}
          onLogout={onLogout}
        />
      </div>
    </aside>
  );
}

// ---------------------------------------------------------------------------
// AdminShell — sidebar (brand, nav, user footer) + main content; mobile drawer + FAB menu
// ---------------------------------------------------------------------------

export default function AdminShell({
  children,
}: {
  children: React.ReactNode;
}) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("user");
  const [loading, setLoading] = useState(true);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const pathname = usePathname();
  const isChatRoute = pathname?.startsWith("/chat") ?? false;

  const fetchMe = useCallback(async () => {
    try {
      const data = await getMe();
      setEmail(data.email || "");
      setRole(data.role || "user");
    } catch {
      window.location.href = "/login";
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMe();
  }, [fetchMe]);

  async function handleLogout() {
    try {
      await apiLogout();
    } catch {
      // ignore — redirect anyway
    }
    window.location.href = "/login";
  }

  const initial = email.charAt(0).toUpperCase();

  if (loading) {
    return (
      <div className="flex min-h-0 w-full flex-1 items-center justify-center overflow-hidden bg-[var(--color-background)]">
        <div className="text-center">
          <div className="mx-auto mb-4 h-10 w-10 animate-spin rounded-full border-4 border-[var(--color-primary)] border-t-transparent" />
          <p className="text-sm text-[var(--color-on-surface-variant)]">Đang tải...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-0 min-w-0 w-full flex-1 flex-row overflow-hidden bg-[var(--color-background)]">
      {/* Desktop sidebar */}
      <DesktopSidebar
        role={role}
        email={email}
        userInitial={initial}
        onLogout={handleLogout}
      />

      {/* Mobile sheet */}
      <Sheet open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
        <SheetContent
          side="left"
          className={`flex h-dvh max-h-dvh flex-col p-0 glass-sidebar ${isChatRoute ? "w-[min(20rem,100vw)]" : "w-[min(18rem,100vw)]"}`}
          showCloseButton={false}
        >
          <SheetHeader className="flex shrink-0 flex-row items-center justify-between border-b border-outline-variant/30 px-4 py-3">
            <SheetTitle className="flex min-w-0 items-center gap-2 text-left text-sm font-semibold text-[var(--color-primary)]">
              <GraduationCap className="h-5 w-5 shrink-0" strokeWidth={2} />
              <span className="min-w-0 truncate" style={{ textShadow: "0 0 8px var(--color-primary)" }}>
                Luật Giáo dục AI
              </span>
            </SheetTitle>
            <SheetClose className="rounded-md p-1 text-[var(--color-on-surface-variant)] hover:bg-surface-container-high">
              <X className="h-5 w-5" />
              <span className="sr-only">Đóng menu</span>
            </SheetClose>
          </SheetHeader>

          <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
            <div className="surface-scroll min-h-0 flex-1 overflow-y-auto overflow-x-hidden">
              {isChatRoute ? (
                <ChatNavSection onNavigate={() => setMobileMenuOpen(false)} />
              ) : null}
              <NavList
                items={NAV_ITEMS}
                role={role}
                onItemClick={() => setMobileMenuOpen(false)}
                hideChatNav={isChatRoute}
                navClassName="px-2 py-3"
              />
            </div>
            <SidebarUserFooter
              email={email}
              role={role}
              userInitial={initial}
              onLogout={handleLogout}
            />
          </div>
        </SheetContent>
      </Sheet>

      {/* Main column — flex-1 + min-h-0 so tall page content cannot grow past the shell */}
      <div className="relative flex min-h-0 min-w-0 flex-1 basis-0 flex-col overflow-hidden">
        <button
          type="button"
          onClick={() => setMobileMenuOpen(true)}
          className="fixed z-40 flex h-11 w-11 items-center justify-center rounded-xl border border-outline-variant/35 bg-surface/95 text-[var(--color-on-surface-variant)] shadow-md backdrop-blur-md transition-colors hover:bg-surface-container-high md:hidden"
          style={{
            top: "max(0.75rem, env(safe-area-inset-top, 0px))",
            left: "max(0.75rem, env(safe-area-inset-left, 0px))",
          }}
          aria-label="Mở menu điều hướng"
        >
          <Menu className="h-5 w-5" aria-hidden />
        </button>

        <main className="flex min-h-0 min-w-0 flex-1 basis-0 flex-col overflow-hidden overscroll-none pl-14 md:pl-0">
          {children}
        </main>
      </div>
    </div>
  );
}
