import { Hand, Shield } from "lucide-react";

export function HITLBreakpointCard() {
  return (
    <div
      className="glass-card relative overflow-hidden rounded-xl border-l-4 px-4 py-4 shadow-glass-card"
      style={{ borderLeftColor: "var(--color-ai-accent)" }}
      role="region"
      aria-label="Điểm dừng xác nhận từ người kiểm duyệt"
    >
      {/* Decorative glow */}
      <div className="pointer-events-none absolute -top-8 -right-8 size-24 rounded-full bg-[var(--color-ai-accent)]/10 blur-2xl" />

      {/* Header */}
      <div className="relative flex items-center gap-2.5">
        <div className="flex size-8 items-center justify-center rounded-lg border border-[var(--color-ai-accent)]/35 bg-[var(--color-ai-accent)]/10">
          <Shield size={16} className="text-[var(--color-ai-accent)]" aria-hidden />
        </div>
        <h3 className="text-sm font-semibold text-[var(--color-on-surface)]">
          Xác nhận từ người kiểm duyệt
        </h3>
        <Hand size={14} className="ml-auto text-[var(--color-ai-accent)] opacity-65" aria-hidden />
      </div>

      {/* Explanatory text */}
      <p className="relative mt-2 text-xs leading-relaxed text-on-surface-variant">
        Trước khi tiếp tục, hệ thống cần xác nhận từ người kiểm duyệt. Tính năng
        này đang được phát triển — các thao tác bên dưới tạm thời bị vô hiệu hoá.
      </p>

      {/* Disabled action buttons */}
      <div className="relative mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          disabled
          className="rounded-lg border border-[var(--color-ai-accent)]/30 bg-[var(--color-ai-accent)]/8 px-3 py-1.5 text-xs font-medium text-[var(--color-ai-accent)]/55 cursor-not-allowed opacity-40 backdrop-blur-sm transition-all"
          aria-label="Tiếp tục (sắp ra mắt)"
        >
          Tiếp tục
        </button>
        <button
          type="button"
          disabled
          className="rounded-lg border border-outline-variant/60 bg-surface-container/80 px-3 py-1.5 text-xs font-medium text-on-surface-variant/50 cursor-not-allowed opacity-40 backdrop-blur-sm transition-all"
          aria-label="Chờ (sắp ra mắt)"
        >
          Chờ
        </button>
        <button
          type="button"
          disabled
          className="rounded-lg border border-outline-variant/60 bg-surface-container/80 px-3 py-1.5 text-xs font-medium text-on-surface-variant/50 cursor-not-allowed opacity-40 backdrop-blur-sm transition-all"
          aria-label="Chỉnh sửa (sắp ra mắt)"
        >
          Chỉnh sửa
        </button>
      </div>
    </div>
  );
}
