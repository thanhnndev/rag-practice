"use client";

import { useState, useCallback } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Eye,
  EyeOff,
  Lock,
  Mail,
  RefreshCw,
  CheckCircle,
  AlertCircle,
  MailOpen,
  ChevronRight,
} from "lucide-react";

import logoSrc from "@/assets/logo.png";
import { getMe } from "@/lib/admin-api";

// ─── State ───────────────────────────────────────────────────────────────────

type AuthStatus = "idle" | "submitting" | "error";
type ResendStatus = "idle" | "resending" | "success" | "error";

interface AuthState {
  status: AuthStatus;
  errorMessage: string;
  resendStatus: ResendStatus;
  resendMessage: string;
}

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [auth, setAuth] = useState<AuthState>({
    status: "idle",
    errorMessage: "",
    resendStatus: "idle",
    resendMessage: "",
  });

  const clearAuth = useCallback(
    () =>
      setAuth({
        status: "idle",
        errorMessage: "",
        resendStatus: "idle",
        resendMessage: "",
      }),
    []
  );

  // ─── Login ────────────────────────────────────────────────────────────────

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    clearAuth();
    setAuth((s) => ({ ...s, status: "submitting", errorMessage: "" }));

    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ email, password }),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setAuth((s) => ({
          ...s,
          status: "error",
          errorMessage:
            data.error || "Đăng nhập không thành công. Vui lòng kiểm tra lại thông tin.",
          resendStatus: "idle",
          resendMessage: "",
        }));
        return;
      }

      await res.json();

      try {
        const meData = await getMe();
        if (meData.role === "admin") { router.push("/admin"); return; }
      } catch { /* default */ }

      router.push("/chat");
    } catch {
      setAuth((s) => ({
        ...s,
        status: "error",
        errorMessage: "Lỗi mạng. Vui lòng thử lại.",
        resendStatus: "idle",
        resendMessage: "",
      }));
    }
  }

  // ─── Resend ──────────────────────────────────────────────────────────────

  async function handleResendVerification() {
    if (!email.trim()) {
      setAuth((s) => ({
        ...s,
        status: "error",
        errorMessage: "Vui lòng nhập địa chỉ email để gửi lại email xác thực.",
        resendStatus: "error",
        resendMessage: "Thiếu địa chỉ email nhận thư xác thực.",
      }));
      return;
    }
    setAuth((s) => ({
      ...s,
      resendStatus: "resending",
      resendMessage: "",
    }));

    try {
      const res = await fetch("/api/auth/resend-verification", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim() }),
        credentials: "include",
      });

      if (res.ok) {
        setAuth((s) => ({
          ...s,
          resendStatus: "success",
          resendMessage: "Email xác thực đã được gửi lại. Vui lòng kiểm tra hộp thư — kể cả thư mục Spam.",
        }));
      } else {
        const data = await res.json().catch(() => ({}));
        setAuth((s) => ({
          ...s,
          resendStatus: "error",
          resendMessage:
            data.message || data.error || "Không thể gửi lại email. Vui lòng thử lại sau.",
        }));
      }
    } catch {
      setAuth((s) => ({
        ...s,
        resendStatus: "error",
        resendMessage: "Lỗi mạng. Vui lòng thử lại.",
      }));
    }
  }

  // ─── Derived ────────────────────────────────────────────────────────────

  const isSubmitting = auth.status === "submitting";
  const isResending  = auth.resendStatus === "resending";
  const resendSucceeded = auth.resendStatus === "success";
  const resendFailed = auth.resendStatus === "error";
  const isError       = auth.status === "error";
  const isIdle        = auth.status === "idle";

  const isUnverifiedEmail =
    isError &&
    /verified|verification|verify|xác thực|xac thuc|chưa xác minh|chua xac minh/i.test(auth.errorMessage) &&
    Boolean(email.trim());

  // ─── Render ─────────────────────────────────────────────────────────────

  return (
    <div className="flex h-[100dvh] w-full overflow-hidden bg-surface text-on-surface antialiased">

      {/* ── Left: Brand Panel ───────────────────────────────────────────── */}
      <div className="relative hidden md:flex md:w-5/12 lg:w-1/2 items-center justify-center overflow-hidden bg-surface-container-low p-12">
        <div
          className="pointer-events-none absolute inset-0 opacity-20"
          aria-hidden
          style={{ background: "radial-gradient(circle at 20% 30%, var(--color-primary-fixed-dim) 0%, transparent 50%)" }}
        />
        <div
          className="pointer-events-none absolute inset-0 opacity-20"
          aria-hidden
          style={{ background: "radial-gradient(circle at 80% 80%, var(--color-secondary-fixed-dim) 0%, transparent 50%)" }}
        />

        <div className="glass-card relative z-10 flex w-full max-w-md flex-col items-center rounded-[2rem] p-10 text-center animate-fade-up">
          <div className="mb-8 flex size-32 items-center justify-center rounded-full bg-surface-container-lowest p-4 shadow-sm">
            <Image src={logoSrc} alt="Luật Giáo dục AI" width={112} height={112} className="h-full w-full object-contain" priority />
          </div>
          <h1 className="text-headline-xl mb-4 font-bold tracking-tight text-primary-deep">
            Luật Giáo dục AI
          </h1>
          <p className="text-body-lg mb-8 text-on-surface-variant">
            Trợ lý trí tuệ nhân tạo chuyên biệt về luật giáo dục Việt Nam.
          </p>
          <div className="rounded-xl border border-primary-deep/10 bg-primary-deep/5 p-6">
            <p className="text-body-md text-on-surface-variant italic">
              &ldquo;Xây dựng một tương lai giáo dục bền vững thông qua trí tuệ pháp lý.&rdquo;
            </p>
          </div>
        </div>
      </div>

      {/* ── Right: Form ──────────────────────────────────────────────────── */}
      <div className="z-10 flex w-full flex-1 items-center justify-center overflow-y-auto bg-surface-container-lowest p-6 shadow-[-20px_0_40px_rgba(0,0,0,0.02)] md:w-7/12 md:p-12 lg:w-1/2 lg:p-24">
        <div className="w-full max-w-md animate-fade-up animate-delay-200">

          {/* Mobile logo */}
          <div className="mb-8 flex flex-col items-center md:hidden">
            <Image src={logoSrc} alt="" width={56} height={56} className="size-14 object-contain" />
          </div>

          {/* Heading */}
          <div className="mb-10">
            <h2 className="mb-2 text-3xl font-bold tracking-tight text-on-surface sm:text-4xl md:text-display-lg">
              Đăng nhập
            </h2>
            <p className="text-body-md text-on-surface-variant">
              Chào mừng bạn quay trở lại nền tảng.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-6">

            {/* ══ Feedback Banner ══════════════════════════════════════════ */}
            {/* Error — general */}
            {isError && !isUnverifiedEmail && (
              <div className="flex items-start gap-3 rounded-2xl border border-error/30 bg-error-container px-4 py-4 animate-fade-up">
                <AlertCircle className="mt-0.5 size-5 shrink-0 text-error" />
                <div>
                  <p className="text-legal-sm font-medium text-on-error-container">
                    {auth.errorMessage}
                  </p>
                </div>
              </div>
            )}

            {/* Success — resend confirmation */}
            {resendSucceeded && !isUnverifiedEmail && (
              <div className="flex items-start gap-3 rounded-2xl border border-secondary/30 bg-secondary-container/20 px-4 py-4 animate-fade-up">
                <CheckCircle className="mt-0.5 size-5 shrink-0 text-secondary" />
                <div>
                  <p className="text-legal-sm font-medium text-on-secondary-container">
                    Email xác thực đã được gửi lại.
                  </p>
                  <p className="text-legal-sm mt-1 text-on-secondary-container/70">
                    Vui lòng kiểm tra hộp thư — kể cả thư mục Spam.
                  </p>
                </div>
              </div>
            )}

            {/* Error + resend CTA — email chưa xác thực */}
            {isUnverifiedEmail && (
              <div className="space-y-3 rounded-3xl border border-error/25 bg-error-container/95 px-4 py-4 shadow-[0_16px_40px_rgba(179,38,30,0.12)] ring-1 ring-white/45 animate-fade-up">
                <div className="flex items-start gap-3">
                  <AlertCircle className="mt-0.5 size-5 shrink-0 text-error" />
                  <div>
                    <p className="text-legal-sm font-medium text-on-error-container">
                      {auth.errorMessage}
                    </p>
                  </div>
                </div>

                {/* Resend card */}
                <div className="rounded-2xl border border-error/15 bg-surface-container-lowest/70 p-4 shadow-inner shadow-white/40">
                  <div className="mb-3 flex items-center gap-2">
                    <MailOpen className="size-4 text-on-error-container/70" />
                    <p className="text-legal-sm font-medium text-on-error-container/80">
                      Chưa nhận được email?
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={handleResendVerification}
                    disabled={isResending}
                    className="group flex w-full items-center justify-center gap-2.5 rounded-xl bg-on-error-container/15 px-4 py-3 text-legal-sm font-semibold text-on-error-container transition-all duration-200 hover:bg-on-error-container/25 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {isResending ? (
                      <>
                        <span className="size-4 shrink-0 animate-spin rounded-full border-2 border-current border-t-transparent" />
                        <span>Đang gửi lại…</span>
                      </>
                    ) : (
                      <>
                        <RefreshCw className="size-4 shrink-0 transition-transform group-hover:-rotate-45 group-active:rotate-90" />
                        <span>Gửi lại email xác thực</span>
                        <ChevronRight className="size-3 shrink-0 opacity-60 transition-transform group-hover:translate-x-0.5" />
                      </>
                    )}
                  </button>

                  {(resendSucceeded || resendFailed) && (
                    <div
                      className={`mt-3 flex items-start gap-2 rounded-xl px-3 py-2 ${
                        resendSucceeded
                          ? "bg-secondary-container/35 text-on-secondary-container"
                          : "bg-error/10 text-on-error-container"
                      }`}
                      aria-live="polite"
                    >
                      {resendSucceeded ? (
                        <CheckCircle className="mt-0.5 size-4 shrink-0 text-secondary" />
                      ) : (
                        <AlertCircle className="mt-0.5 size-4 shrink-0 text-error" />
                      )}
                      <p className="text-legal-sm">
                        {auth.resendMessage}
                      </p>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* ══ Email field ═════════════════════════════════════════════════ */}
            <div>
              <label htmlFor="email" className="text-label-caps mb-2 block font-semibold uppercase tracking-wide text-on-surface-variant">
                Email
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-outline" aria-hidden />
                <input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    if (!isIdle) clearAuth();
                  }}
                  placeholder="name@school.edu.vn"
                  className="text-body-md w-full rounded-xl border border-outline-variant bg-surface-container-lowest py-3 pl-12 pr-4 text-on-surface shadow-sm outline-none transition-all placeholder:text-outline-variant focus:border-primary-deep focus:ring-2 focus:ring-primary-deep/35"
                />
              </div>
            </div>

            {/* ══ Password field ══════════════════════════════════════════════ */}
            <div>
              <div className="mb-2 flex items-center justify-between gap-3">
                <label htmlFor="password" className="text-label-caps block font-semibold uppercase tracking-wide text-on-surface-variant">
                  Mật khẩu
                </label>
                <Link href="#" onClick={(e) => e.preventDefault()} className="text-legal-sm text-primary-deep transition-colors hover:text-primary-container">
                  Quên mật khẩu?
                </Link>
              </div>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-outline" aria-hidden />
                <input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="text-body-md w-full rounded-xl border border-outline-variant bg-surface-container-lowest py-3 pl-12 pr-12 text-on-surface shadow-sm outline-none transition-all placeholder:text-outline-variant focus:border-primary-deep focus:ring-2 focus:ring-primary-deep/35"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-outline transition-colors hover:text-on-surface"
                  aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                >
                  {showPassword ? <EyeOff className="size-5" /> : <Eye className="size-5" />}
                </button>
              </div>
            </div>

            {/* ══ Remember me ═══════════════════════════════════════════════ */}
            <div className="flex items-center">
              <input
                id="remember-me"
                name="remember-me"
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="size-4 rounded border-outline-variant bg-surface-container-lowest text-primary-deep focus:ring-primary-deep/40"
              />
              <label htmlFor="remember-me" className="text-legal-sm ml-2 block text-on-surface-variant">
                Ghi nhớ đăng nhập
              </label>
            </div>

            {/* ══ Submit button ══════════════════════════════════════════════ */}
            <button
              type="submit"
              disabled={isSubmitting}
              className="text-headline-lg w-full rounded-[1rem] border border-transparent bg-primary-container px-4 py-3 font-semibold text-on-primary shadow-sm transition-all duration-300 hover:bg-primary-deep hover:shadow-[0_0_20px_rgba(26,86,219,0.4)] focus:outline-none focus:ring-2 focus:ring-primary-deep focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isSubmitting ? "Đang đăng nhập…" : "Đăng nhập"}
            </button>
          </form>

          {/* Register link */}
          <p className="text-legal-sm mt-10 text-center text-on-surface-variant">
            Chưa có tài khoản?{" "}
            <Link href="/register" className="font-bold text-primary-deep transition-colors hover:text-primary-container">
              Đăng ký ngay
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}