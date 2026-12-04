"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { CheckCircle, XCircle, Mail, ArrowRight, Loader2, RefreshCw, GraduationCap } from "lucide-react";

type VerificationState = "loading" | "success" | "error" | "no_token" | "resend_success";

interface VerificationResult {
  valid: boolean;
  error?: string;
  email?: string;
}

interface ResendResult {
  success: boolean;
  message?: string;
}

export default function VerifyEmailPage() {
  const router = useRouter();
  const [verificationState, setVerificationState] = useState<VerificationState>("loading");
  const [errorMessage, setErrorMessage] = useState("");
  const [userEmail, setUserEmail] = useState("");
  const [resendLoading, setResendLoading] = useState(false);
  const [resendMessage, setResendMessage] = useState("");

  useEffect(() => {
    async function verifyToken() {
      const params = new URLSearchParams(window.location.search);
      const token = params.get("token");

      if (!token) {
        setVerificationState("no_token");
        return;
      }

      try {
        const res = await fetch(`/api/auth/verify-email?token=${encodeURIComponent(token)}`);

        if (!res.ok) {
          setVerificationState("error");
          setErrorMessage("Đã xảy ra lỗi khi xác thực. Vui lòng thử lại.");
          return;
        }

        const data: VerificationResult = await res.json();

        if (data.valid) {
          setVerificationState("success");
        } else {
          setVerificationState("error");
          // Set specific error messages based on error
          switch (data.error) {
            case "invalid":
              setErrorMessage("Mã xác thực không hợp lệ.");
              break;
            case "expired":
              setErrorMessage("Mã xác thực đã hết hạn.");
              break;
            case "already_verified":
              setVerificationState("loading");
              setErrorMessage("Email này đã được xác thực. Đang chuyển đến đăng nhập...");
              setTimeout(() => router.push("/login"), 800);
              break;
            default:
              setErrorMessage("Xác thực không thành công. Vui lòng thử lại.");
          }
          // Store email for resend if available
          if (data.email) {
            setUserEmail(data.email);
          }
        }
      } catch {
        setVerificationState("error");
        setErrorMessage("Lỗi kết nối. Vui lòng kiểm tra internet và thử lại.");
      }
    }

    verifyToken();
  }, []);

  async function handleResendVerification() {
    if (!userEmail) {
      setResendMessage("Không có thông tin email. Vui lòng đăng ký lại.");
      return;
    }

    setResendLoading(true);
    setResendMessage("");

    try {
      const res = await fetch("/api/auth/resend-verification", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: userEmail }),
      });

      const data: ResendResult = await res.json();

      if (res.ok && data.success) {
        setResendMessage("Đã gửi email xác thực mới. Vui lòng kiểm tra hộp thư.");
      } else {
        setResendMessage(data.message || "Không thể gửi lại email. Vui lòng thử lại.");
      }
    } catch {
      setResendMessage("Lỗi kết nối. Vui lòng thử lại sau.");
    } finally {
      setResendLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center relative overflow-hidden">
      {/* Ambient Background Elements */}
      <div className="absolute inset-0 z-0 pointer-events-none">
        {/* Top-left glow */}
        <div className="absolute top-[-10%] left-[-10%] w-[50%] h-[50%] bg-primary-container rounded-full blur-[150px] opacity-20" />
        {/* Bottom-right glow */}
        <div className="absolute bottom-[-10%] right-[-10%] w-[50%] h-[50%] bg-secondary-container rounded-full blur-[150px] opacity-10" />
        {/* Grid pattern */}
        <div
          className="absolute inset-0 opacity-50"
          style={{
            backgroundImage: `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='40' height='40'%3E%3Ccircle cx='20' cy='20' r='1' fill='rgba(255,255,255,0.05)'/%3E%3C/svg%3E")`,
          }}
        />
      </div>

      {/* Main Content Canvas */}
      <main className="relative z-10 w-full max-w-md px-5">
        {/* Brand Header */}
        <div className="text-center mb-10">
          <h1 className="text-4xl sm:text-5xl font-bold text-primary tracking-tight flex flex-col items-center justify-center gap-3 mb-4">
            <GraduationCap className="size-12 text-primary" strokeWidth={1.75} />
            <span className="text-center font-heading leading-tight">
              Luật Giáo dục AI
            </span>
          </h1>
          <p className="text-lg text-on-surface-variant">Xác Thực Email</p>
          <p className="text-sm text-outline mt-1">Xác minh địa chỉ email của bạn</p>
        </div>

        {/* Glassmorphism Result Card */}
        <div className="glass-card rounded-2xl p-8 sm:p-10">
          {/* Loading State */}
          {verificationState === "loading" && (
            <div className="flex flex-col items-center gap-5 py-8">
              <Loader2 className="w-16 h-16 text-primary animate-spin" />
              <p className="text-on-surface-variant">Đang xác thực email...</p>
            </div>
          )}

          {/* Success State */}
          {verificationState === "success" && (
            <div className="flex flex-col items-center gap-6 py-4">
              <div className="flex flex-col items-center gap-3">
                <CheckCircle className="w-16 h-16 text-primary" />
                <p className="text-lg text-center font-medium text-on-surface">
                  Xác thực email thành công!
                </p>
                <p className="text-sm text-center text-on-surface-variant">
                  Tài khoản của bạn đã được kích hoạt.
                </p>
              </div>
              <button
                onClick={() => router.push("/login")}
                className="w-full bg-primary-container text-on-primary-container hover:bg-secondary hover:text-on-secondary font-medium py-4 rounded-lg transition-all duration-200 flex justify-center items-center gap-2"
              >
                Đăng nhập ngay
                <ArrowRight className="w-5 h-5" />
              </button>
            </div>
          )}

          {/* Error State */}
          {verificationState === "error" && (
            <div className="flex flex-col items-center gap-5 py-4">
              <div className="flex flex-col items-center gap-3">
                <XCircle className="w-16 h-16 text-error" />
                <p className="text-lg text-center font-medium text-on-surface">
                  Xác thực không thành công
                </p>
                <p className="text-sm text-center text-error">
                  {errorMessage}
                </p>
              </div>

              {/* Resend Button */}
              <button
                onClick={handleResendVerification}
                disabled={resendLoading}
                className="w-full bg-primary-container text-on-primary-container hover:bg-secondary hover:text-on-secondary font-medium py-4 rounded-lg transition-all duration-200 flex justify-center items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {resendLoading ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin" />
                    Đang gửi...
                  </>
                ) : (
                  <>
                    <RefreshCw className="w-5 h-5" />
                    Gửi lại email xác thực
                  </>
                )}
              </button>

              {/* Resend Message Feedback */}
              {resendMessage && (
                <p className={`text-sm text-center ${resendMessage.includes("thành công") || resendMessage.includes("Đã gửi") ? "text-primary" : "text-error"}`}>
                  {resendMessage}
                </p>
              )}
            </div>
          )}

          {/* No Token State */}
          {verificationState === "no_token" && (
            <div className="flex flex-col items-center gap-5 py-4">
              <div className="flex flex-col items-center gap-3">
                <Mail className="w-16 h-16 text-outline" />
                <p className="text-lg text-center font-medium text-on-surface">
                  Không có mã xác thực
                </p>
                <p className="text-sm text-center text-on-surface-variant">
                  Không có mã xác thực trong liên kết. Vui lòng kiểm tra email và thử lại.
                </p>
              </div>
              <Link
                href="/register"
                className="w-full bg-primary-container text-on-primary-container hover:bg-secondary hover:text-on-secondary font-medium py-4 rounded-lg transition-all duration-200 flex justify-center items-center gap-2"
              >
                Quay lại Đăng Ký
                <ArrowRight className="w-5 h-5" />
              </Link>
            </div>
          )}
        </div>

        {/* Footer Links */}
        <div className="mt-6 text-center text-sm text-outline">
          <Link
            href="/login"
            className="hover:text-on-surface transition-colors"
          >
            Đã có tài khoản? Đăng nhập
          </Link>
        </div>
      </main>
    </div>
  );
}