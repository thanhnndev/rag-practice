import AdminShell from "@/components/AdminShell";
import { DashboardProviders } from "@/components/dashboard-providers";
import { SessionsProvider } from "@/lib/sessions-context";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  /* Full-viewport shell off document flow — content height cannot grow the page (no body + inner double scroll). */
  return (
    <DashboardProviders>
      <div className="fixed inset-0 z-0 flex min-h-0 flex-col overflow-hidden overscroll-none bg-[var(--color-background)]">
        <SessionsProvider>
          <AdminShell>{children}</AdminShell>
        </SessionsProvider>
      </div>
    </DashboardProviders>
  );
}
