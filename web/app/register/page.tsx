"use client";

import { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import {
  ArrowRight,
  Brain,
  CheckCircle,
  ClipboardCheck,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Mail,
  User,
} from "lucide-react";

import logoSrc from "@/assets/logo.png";

export default function RegisterPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [confirmPassword, setConfirmPassword] = useState("");
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  const [fullNameError, setFullNameError] = useState("");
  const [emailError, setEmailError] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [confirmError, setConfirmError] = useState("");

  function validateForm(): boolean {
    let valid = true;
    setFullNameError("");
    setEmailError("");
    setPasswordError("");
    setConfirmError("");

    if (!fullName.trim()) {
      setFullNameError("Họ và tên không được để trống.");
      valid = false;
    }

    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!email.trim()) {
      setEmailError("Email không được để trống.");
      valid = false;
    } else if (!emailRegex.test(email)) {
      setEmailError("Email không hợp lệ. Vui lòng nhập đúng định dạng.");
      valid = false;
    }

    if (!password) {
      setPasswordError("Mật khẩu không được để trống.");
      valid = false;
    } else if (password.length < 8) {
      setPasswordError("Mật khẩu phải có ít nhất 8 ký tự.");
      valid = false;
    }

    if (!confirmPassword) {
      setConfirmError("Vui lòng xác nhận mật khẩu.");
      valid = false;
    } else if (confirmPassword !== password) {
      setConfirmError("Mật khẩu xác nhận không khớp.");
      valid = false;
    }

    return valid;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setSuccess(false);

    if (!termsAccepted) {
      setError(
        "Vui lòng đồng ý với Điều khoản sử dụng và Chính sách bảo mật.",
      );
      return;
    }

    if (!validateForm()) {
      return;
    }

    setLoading(true);

    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email,
          password,
          fullName: fullName.trim(),
        }),
        credentials: "include",
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setError(data.error || "Đăng ký không thành công. Vui lòng thử lại.");
        return;
      }

      setSuccess(true);
    } catch {
      setError("Lỗi mạng. Vui lòng thử lại.");
    } finally {
      setLoading(false);
    }
  }

  const inputBase =
    "text-body-md w-full rounded-xl border border-outline-variant bg-surface-container-lowest py-3 pl-10 pr-4 text-on-surface outline-none transition-all duration-200 placeholder:text-outline-variant focus:border-primary-deep focus:ring-2 focus:ring-primary-deep/35";

  return (
    <div className="flex min-h-screen flex-col bg-surface text-body-md text-on-surface antialiased selection:bg-primary-container selection:text-on-primary-container">
      <main className="relative flex flex-grow items-center justify-center overflow-hidden p-4 md:p-10">
        <div
          className="pointer-events-none absolute -left-[5%] -top-[10%] h-[40%] w-[40%] rounded-full bg-primary-fixed opacity-30 blur-[100px]"
          aria-hidden
        />
        <div
          className="pointer-events-none absolute -bottom-[10%] -right-[5%] h-[30%] w-[30%] rounded-full bg-secondary-fixed opacity-20 blur-[80px]"
          aria-hidden
        />

        <div className="relative z-10 mx-auto grid min-h-[600px] w-full max-w-7xl grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Left — template */}
          <div className="relative hidden flex-col justify-between overflow-hidden rounded-[24px] border border-outline-variant/30 bg-surface-container-low p-8 lg:flex ai-glow">
            <div
              className="pointer-events-none absolute right-0 top-0 h-64 w-64 rounded-bl-full bg-linear-to-br from-primary-deep/10 to-transparent"
              aria-hidden
            />
            <div className="relative z-10">
              <div className="mb-8 flex items-center gap-3">
                <div className="flex size-12 items-center justify-center overflow-hidden rounded-xl bg-primary-container text-on-primary shadow-md">
                  <Image
                    src={logoSrc}
                    alt=""
                    width={32}
                    height={32}
                    className="size-8 object-contain"
                  />
                </div>
                <h1 className="text-headline-xl font-bold tracking-tight text-primary-deep">
                  Luật Giáo dục AI
                </h1>
              </div>
              <h2 className="text-display-lg mb-4 leading-tight text-on-surface">
                Kiến tạo tương lai
                <br />
                <span className="text-primary-deep">giáo dục pháp lý.</span>
              </h2>
              <p className="text-body-lg max-w-md text-on-surface-variant">
                Hệ thống tra cứu AI chuyên sâu về luật giáo dục, dành cho cán bộ
                quản lý và nhà giáo tại Việt Nam — có trích dẫn nguồn, phạm vi
                dữ liệu rõ ràng.
              </p>
            </div>
            <div className="relative z-10 mt-16 space-y-4">
              <div className="glass-panel flex transform items-start gap-4 rounded-xl p-4 transition-transform duration-300 hover:-translate-y-1">
                <div className="flex size-10 shrink-0 items-center justify-center rounded-full bg-secondary-container text-on-secondary-container">
                  <ClipboardCheck className="size-5" aria-hidden />
                </div>
                <div>
                  <h3 className="text-body-lg mb-1 font-semibold text-on-surface">
                    Độ tin cậy cao
                  </h3>
                  <p className="text-legal-sm text-on-surface-variant">
                    Trích dẫn gắn văn bản trong kho đã ingest; không thay cho
                    tư vấn pháp lý chính thức.
                  </p>
                </div>
              </div>
              <div className="glass-panel flex transform items-start gap-4 rounded-xl p-4 transition-transform duration-300 hover:-translate-y-1">
                <div className="flex size-10 shrink-0 items-center justify-center rounded-full bg-tertiary-container text-on-tertiary-container">
                  <Brain className="size-5" aria-hidden />
                </div>
                <div>
                  <h3 className="text-body-lg mb-1 font-semibold text-on-surface">
                    Chuyên môn ngữ cảnh
                  </h3>
                  <p className="text-legal-sm text-on-surface-variant">
                    GraphRAG trong phạm vi giáo dục Việt Nam, bám quan hệ giữa
                    các văn bản.
                  </p>
                </div>
              </div>
            </div>
            <div className="relative z-10 mt-auto pt-8">
              <div className="inline-flex items-center gap-2 rounded-full border border-outline-variant/50 bg-surface-container-high px-3 py-1.5">
                <span className="size-2 rounded-full bg-secondary motion-safe:animate-pulse" />
                <span className="text-label-caps text-on-surface-variant">
                  Hệ thống đang hoạt động tốt
                </span>
              </div>
            </div>
          </div>

          {/* Right — form */}
          <div className="flex items-center justify-center p-2 md:p-8">
            <div className="glass-panel ai-glow w-full max-w-md rounded-[24px] p-8 shadow-[0_10px_30px_-10px_rgba(26,86,219,0.15)] md:p-10">
              <div className="mb-8 flex items-center justify-center gap-3 lg:hidden">
                <div className="flex size-10 items-center justify-center overflow-hidden rounded-lg bg-primary-container text-on-primary shadow-sm">
                  <Image
                    src={logoSrc}
                    alt=""
                    width={28}
                    height={28}
                    className="size-7 object-contain"
                  />
                </div>
                <span className="text-headline-lg font-bold tracking-tight text-primary-deep">
                  Luật Giáo dục AI
                </span>
              </div>

              {success ? (
                <div className="flex flex-col items-center gap-6 py-4">
                  <CheckCircle
                    className="size-16 text-primary-deep"
                    strokeWidth={1.75}
                    aria-hidden
                  />
                  <div className="text-center">
                    <p className="text-body-lg mb-2 font-semibold text-on-surface">
                      Đăng ký thành công!
                    </p>
                    <p className="text-legal-sm text-on-surface-variant">
                      Vui lòng kiểm tra email để xác thực tài khoản.
                    </p>
                  </div>
                  <Link
                    href="/login"
                    className="text-body-md flex w-full items-center justify-center gap-2 rounded-xl bg-primary-deep px-6 py-3.5 font-semibold text-on-primary shadow-sm transition-all duration-300 hover:bg-primary-container hover:shadow-md motion-safe:hover:-translate-y-0.5 focus:outline-none focus:ring-2 focus:ring-primary-deep focus:ring-offset-2"
                  >
                    Đăng nhập ngay
                    <ArrowRight className="size-5" aria-hidden />
                  </Link>
                </div>
              ) : (
                <>
                  <div className="mb-8 text-center lg:text-left">
                    <h2 className="text-headline-xl mb-2 font-bold text-on-surface">
                      Tạo tài khoản
                    </h2>
                    <p className="text-body-md text-on-surface-variant">
                      Bắt đầu trải nghiệm trợ lý pháp lý giáo dục của bạn.
                    </p>
                  </div>

                  <form onSubmit={handleSubmit} className="space-y-4">
                    {error && (
                      <div
                        className="rounded-xl border border-error/30 bg-error-container px-4 py-3 text-legal-sm text-on-error-container"
                        role="alert"
                      >
                        {error}
                      </div>
                    )}

                    <div>
                      <label
                        htmlFor="fullName"
                        className="text-label-caps mb-2 block font-semibold tracking-wide text-on-surface-variant"
                      >
                        Họ và tên
                      </label>
                      <div className="relative">
                        <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-outline">
                          <User className="size-5" aria-hidden />
                        </div>
                        <input
                          id="fullName"
                          name="fullName"
                          type="text"
                          autoComplete="name"
                          required
                          value={fullName}
                          onChange={(e) => {
                            setFullName(e.target.value);
                            setFullNameError("");
                          }}
                          placeholder="Ví dụ: Nguyễn Văn A"
                          className={`${inputBase} ${fullNameError ? "border-error/70" : ""}`}
                        />
                      </div>
                      {fullNameError && (
                        <p className="mt-1.5 text-legal-sm text-error">
                          {fullNameError}
                        </p>
                      )}
                    </div>

                    <div>
                      <label
                        htmlFor="email"
                        className="text-label-caps mb-2 block font-semibold tracking-wide text-on-surface-variant"
                      >
                        Email công việc
                      </label>
                      <div className="relative">
                        <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-outline">
                          <Mail className="size-5" aria-hidden />
                        </div>
                        <input
                          id="email"
                          name="email"
                          type="email"
                          autoComplete="email"
                          required
                          value={email}
                          onChange={(e) => {
                            setEmail(e.target.value);
                            setEmailError("");
                          }}
                          placeholder="ten@truonghoc.edu.vn"
                          className={`${inputBase} ${emailError ? "border-error/70" : ""}`}
                        />
                      </div>
                      {emailError && (
                        <p className="mt-1.5 text-legal-sm text-error">
                          {emailError}
                        </p>
                      )}
                    </div>

                    <div>
                      <label
                        htmlFor="password"
                        className="text-label-caps mb-2 block font-semibold tracking-wide text-on-surface-variant"
                      >
                        Mật khẩu
                      </label>
                      <div className="relative">
                        <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-outline">
                          <Lock className="size-5" aria-hidden />
                        </div>
                        <input
                          id="password"
                          name="password"
                          type={showPassword ? "text" : "password"}
                          autoComplete="new-password"
                          required
                          value={password}
                          onChange={(e) => {
                            setPassword(e.target.value);
                            setPasswordError("");
                            if (
                              confirmPassword &&
                              e.target.value !== confirmPassword
                            ) {
                              setConfirmError("Mật khẩu xác nhận không khớp.");
                            } else {
                              setConfirmError("");
                            }
                          }}
                          placeholder="Tạo mật khẩu an toàn"
                          className={`${inputBase} pr-10 ${passwordError ? "border-error/70" : ""}`}
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword((v) => !v)}
                          className="absolute inset-y-0 right-0 flex items-center pr-3 text-outline transition-colors hover:text-on-surface-variant"
                          aria-label={
                            showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"
                          }
                        >
                          {showPassword ? (
                            <EyeOff className="size-5" />
                          ) : (
                            <Eye className="size-5" />
                          )}
                        </button>
                      </div>
                      {passwordError && (
                        <p className="mt-1.5 text-legal-sm text-error">
                          {passwordError}
                        </p>
                      )}
                    </div>

                    <div>
                      <label
                        htmlFor="confirmPassword"
                        className="text-label-caps mb-2 block font-semibold tracking-wide text-on-surface-variant"
                      >
                        Xác nhận mật khẩu
                      </label>
                      <div className="relative">
                        <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-outline">
                          <KeyRound className="size-5" aria-hidden />
                        </div>
                        <input
                          id="confirmPassword"
                          name="confirmPassword"
                          type="password"
                          autoComplete="new-password"
                          required
                          value={confirmPassword}
                          onChange={(e) => {
                            setConfirmPassword(e.target.value);
                            setConfirmError("");
                          }}
                          placeholder="Nhập lại mật khẩu"
                          className={`${inputBase} ${confirmError ? "border-error/70" : ""}`}
                        />
                      </div>
                      {confirmError && (
                        <p className="mt-1.5 text-legal-sm text-error">
                          {confirmError}
                        </p>
                      )}
                    </div>

                    <div className="flex items-start pt-2">
                      <input
                        id="terms"
                        name="terms"
                        type="checkbox"
                        required
                        checked={termsAccepted}
                        onChange={(e) => setTermsAccepted(e.target.checked)}
                        className="mt-0.5 size-5 cursor-pointer rounded border-outline-variant bg-surface-container-lowest text-primary-deep focus:ring-2 focus:ring-primary-deep/40 focus:ring-offset-surface"
                      />
                      <label
                        htmlFor="terms"
                        className="text-legal-sm ml-3 cursor-pointer text-on-surface-variant"
                      >
                        Tôi đồng ý với{" "}
                        <span className="text-primary-deep underline decoration-primary-deep/30 underline-offset-2 transition-colors hover:text-primary-container">
                          Điều khoản dịch vụ
                        </span>{" "}
                        và{" "}
                        <span className="text-primary-deep underline decoration-primary-deep/30 underline-offset-2 transition-colors hover:text-primary-container">
                          Chính sách bảo mật
                        </span>{" "}
                        của Luật Giáo dục AI.
                      </label>
                    </div>

                    <div className="pt-2">
                      <button
                        type="submit"
                        disabled={loading || !termsAccepted}
                        className="text-body-md flex w-full items-center justify-center gap-2 rounded-xl bg-primary-deep px-6 py-3.5 font-semibold text-on-primary shadow-sm transition-all duration-300 hover:bg-primary-container hover:shadow-md motion-safe:hover:-translate-y-0.5 focus:outline-none focus:ring-2 focus:ring-primary-deep focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {loading ? (
                          "Đang đăng ký…"
                        ) : (
                          <>
                            <span>Đăng ký tài khoản</span>
                            <ArrowRight className="size-5" aria-hidden />
                          </>
                        )}
                      </button>
                    </div>
                  </form>

                  <p className="text-legal-sm mt-8 text-center text-on-surface-variant">
                    Đã có tài khoản?{" "}
                    <Link
                      href="/login"
                      className="font-semibold text-primary-deep transition-colors hover:text-primary-container"
                    >
                      Đăng nhập ngay
                    </Link>
                  </p>
                </>
              )}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
