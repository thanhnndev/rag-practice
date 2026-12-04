import {
  ArrowRight,
  BookOpen,
  Brain,
  CheckCircle2,
  Globe,
  Handshake,
  Landmark,
  LayoutDashboard,
  Loader2,
  Lock,
  MoreVertical,
  Network,
  RefreshCw,
  Send,
  Share2,
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";

import logoSrc from "@/assets/logo.png";

export default function Home() {
  return (
    <div className="overflow-x-hidden bg-background text-body-md text-on-background antialiased">
      {/* Header — template: fixed, h-20, logo + brand + nav + primary CTA */}
      <header className="fixed left-0 top-0 z-50 flex h-20 w-full items-center justify-between border-b border-outline-variant/20 bg-surface/60 px-4 backdrop-blur-xl transition-all duration-300 md:px-10">
        <Link href="/" className="flex items-center gap-4">
          <Image
            src={logoSrc}
            alt="Luật Giáo dục AI"
            className="h-10 w-auto rounded-lg object-contain"
            priority
            width={160}
            height={40}
          />
          <span className="text-headline-lg font-bold text-primary-deep hidden md:block">
            Luật Giáo dục AI
          </span>
        </Link>
        <nav className="hidden items-center gap-8 md:flex">
          <Link
            href="/"
            className="font-medium text-on-surface-variant transition-colors hover:text-primary-deep"
          >
            Trang chủ
          </Link>
          <Link
            href="#features"
            className="font-medium text-on-surface-variant transition-colors hover:text-primary-deep"
          >
            Tính năng
          </Link>
          <Link
            href="#library"
            className="font-medium text-on-surface-variant transition-colors hover:text-primary-deep"
          >
            Thư viện pháp luật
          </Link>
          <Link
            href="#guide"
            className="font-medium text-on-surface-variant transition-colors hover:text-primary-deep"
          >
            Hướng dẫn
          </Link>
        </nav>
        <div className="flex items-center gap-3">
          <Link
            href="/login"
            className="text-sm font-medium text-on-surface-variant transition-colors hover:text-primary-deep md:mr-1"
          >
            Đăng nhập
          </Link>
          <Link
            href="/register"
            className="rounded-full bg-primary-deep px-6 py-2.5 text-sm font-bold text-on-primary shadow-md shadow-primary-deep/20 transition-all hover:bg-primary-deep/90 hover:shadow-primary-deep/30"
          >
            Bắt đầu ngay
          </Link>
        </div>
      </header>

      <main className="pb-20 pt-28">
        {/* Hero — template spacing: max-w + px + py-section-gap */}
        <section className="relative mx-auto flex max-w-7xl flex-col items-center gap-16 px-4 py-16 md:px-10 lg:flex-row">
          <div
            className="pointer-events-none absolute left-1/4 top-0 -z-10 size-96 rounded-full bg-primary-fixed/40 blur-3xl mix-blend-multiply"
            aria-hidden
          />
          <div
            className="pointer-events-none absolute bottom-0 right-1/4 -z-10 size-96 rounded-full bg-tertiary-fixed/30 blur-3xl mix-blend-multiply"
            aria-hidden
          />

          <div className="z-10 flex-1 space-y-8">
            <div className="inline-flex items-center gap-2 rounded-full border border-outline-variant/30 bg-surface-container-high px-4 py-2 text-sm font-medium text-primary-deep shadow-sm">
              <span className="size-2.5 shrink-0 rounded-full bg-primary-deep pulse-dot" />
              Phiên bản 2026 - Trợ lý AI pháp lý giáo dục
            </div>
            <h1 className="text-4xl font-bold leading-tight tracking-tight text-on-background md:text-5xl lg:text-display-lg">
              Hệ thống <br />
              <span className="bg-linear-to-r from-primary-deep to-tertiary-container bg-clip-text text-transparent">
                Trí tuệ Luật Giáo dục
              </span>
              <br />
              Việt Nam
            </h1>
            <p className="text-body-lg max-w-2xl leading-relaxed text-on-surface-variant">
              Ứng dụng quy trình làm việc tự chủ (Agentic Workflow) để làm rõ các
              vấn đề pháp lý giáo dục phức tạp. Tra cứu GraphRAG trong{" "}
              <span className="font-semibold text-on-background">
                phạm vi giáo dục
              </span>{" "}
              với trích dẫn nguồn —{" "}
              <span className="text-on-surface-variant">
                không thay cho tư vấn pháp lý; không mở rộng sang lĩnh vực luật
                khác.
              </span>
            </p>
            <div className="flex flex-col gap-4 pt-4 sm:flex-row">
              <Link
                href="/register"
                className="inline-flex items-center justify-center gap-2 rounded-3xl bg-primary-deep px-8 py-4 text-base font-bold text-on-primary shadow-lg shadow-primary-deep/25 transition-all hover:bg-primary-deep/90 hover:shadow-primary-deep/40 motion-safe:hover:-translate-y-0.5"
              >
                Trải nghiệm ngay
                <ArrowRight className="size-5" aria-hidden />
              </Link>
              <Link
                href="#features"
                className="inline-flex items-center justify-center rounded-3xl border-2 border-outline-variant/50 bg-surface px-8 py-4 text-base font-medium text-on-surface transition-all hover:border-outline-variant hover:bg-surface-container-high"
              >
                Tìm hiểu thêm
              </Link>
            </div>
            <div className="mt-8 flex flex-col gap-4 border-t border-outline-variant/30 pt-8 sm:flex-row sm:items-center">
              <div className="flex -space-x-4">
                {["GV", "CB", "QL"].map((initial) => (
                  <div
                    key={initial}
                    className="flex size-12 items-center justify-center overflow-hidden rounded-full border-2 border-surface bg-surface-variant text-xs font-bold text-primary-deep shadow-sm"
                  >
                    {initial}
                  </div>
                ))}
              </div>
              <p className="text-sm font-medium text-on-surface-variant">
                Được tin dùng bởi hơn{" "}
                <span className="font-bold text-primary-deep">5,000+</span>{" "}
                giảng viên và cán bộ quản lý giáo dục.
              </p>
            </div>
          </div>

          {/* Hero glass card — template */}
          <div className="z-10 w-full max-w-xl flex-1 lg:max-w-none">
            <div className="glass-card ai-glow relative overflow-hidden rounded-3xl border border-white/80 p-6">
              <div className="mb-6 flex items-center justify-between border-b border-outline-variant/20 pb-4">
                <div className="flex items-center gap-3">
                  <div className="flex size-12 items-center justify-center rounded-2xl bg-linear-to-br from-primary-deep to-tertiary-container text-on-primary shadow-inner">
                    <Image
                      src={logoSrc}
                      alt=""
                      width={32}
                      height={32}
                      className="size-8 rounded-lg object-contain"
                    />
                  </div>
                  <div>
                    <h3 className="text-xl font-bold leading-tight text-on-background">
                      Luật Giáo dục Agent
                    </h3>
                    <p className="mt-0.5 flex items-center gap-1.5 text-sm font-medium text-secondary">
                      <span className="size-2 rounded-full bg-secondary" />
                      Đang trực tuyến
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  className="rounded-full p-2 text-on-surface-variant transition-colors hover:bg-surface-container"
                  aria-label="Tuỳ chọn"
                >
                  <MoreVertical className="size-5" />
                </button>
              </div>

              <div className="mb-6 space-y-6">
                <div className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-surface-container-high px-5 py-3.5 text-base leading-relaxed text-on-surface shadow-sm">
                    Điều kiện thành lập trường trung học phổ thông chuyên là
                    gì?
                  </div>
                </div>
                <div className="flex justify-start">
                  <div className="w-full max-w-[90%] rounded-2xl rounded-tl-sm border border-outline-variant/30 bg-surface/80 px-5 py-4 shadow-sm backdrop-blur-sm">
                    <div className="mb-3 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-primary-deep">
                      <Loader2
                        className="size-[18px] motion-safe:animate-spin"
                        aria-hidden
                      />
                      Đang tra cứu cơ sở dữ liệu pháp luật...
                    </div>
                    <div className="space-y-2.5 opacity-70">
                      <div className="h-2.5 w-full rounded-full bg-outline-variant/40 motion-safe:animate-pulse" />
                      <div className="h-2.5 w-4/5 rounded-full bg-outline-variant/40 motion-safe:animate-pulse" />
                      <div className="h-2.5 w-2/3 rounded-full bg-outline-variant/40 motion-safe:animate-pulse" />
                    </div>
                  </div>
                </div>
                <div className="flex translate-y-2 justify-start opacity-60 transition-all">
                  <div className="w-full max-w-[90%] rounded-2xl rounded-tl-sm border border-outline-variant/30 border-l-4 border-l-secondary bg-surface/90 px-5 py-4 shadow-sm backdrop-blur-sm">
                    <p className="mb-3 text-base leading-relaxed text-on-surface">
                      Căn cứ theo{" "}
                      <span className="rounded bg-secondary-container px-1.5 py-0.5 font-semibold text-on-secondary-container">
                        Điều 70, Nghị định 125/2024/NĐ-CP
                      </span>{" "}
                      về đầu tư và hoạt động giáo dục...
                    </p>
                  </div>
                </div>
              </div>

              <div className="relative mt-4">
                <input
                  type="text"
                  disabled
                  readOnly
                  placeholder="Nhập câu hỏi pháp lý giáo dục..."
                  className="w-full rounded-full border border-outline-variant/50 bg-surface py-4 pl-5 pr-14 text-base text-on-surface shadow-inner outline-none ring-primary-deep/50 placeholder:text-on-surface-variant focus:ring-2"
                />
                <span className="pointer-events-none absolute right-2 top-1/2 flex size-10 -translate-y-1/2 items-center justify-center rounded-full bg-primary-deep text-on-primary shadow-md">
                  <Send className="size-5" aria-hidden />
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Features */}
        <section
          id="features"
          className="mx-auto max-w-7xl scroll-mt-24 px-4 py-16 md:px-10"
        >
          <div className="mb-16 text-center">
            <h2 className="mb-4 text-3xl font-bold text-on-background md:text-4xl lg:text-5xl">
              Trải nghiệm pháp lý thế hệ mới
            </h2>
            <p className="text-body-lg mx-auto max-w-3xl text-lg text-on-surface-variant">
              Chuẩn mực UX 2026: Trực quan, minh bạch và định hướng hành động
              cho ngành Giáo dục.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-8 md:grid-cols-2 lg:grid-cols-4">
            {[
              {
                icon: Brain,
                title: "Minh bạch suy luận",
                body:
                  'Áp dụng chuỗi suy luận rõ ràng, AI hiển thị từng bước phân tích và lập luận logic, loại bỏ tính chất "hộp đen".',
                iconWrap:
                  "bg-primary-container/80 border-primary/10 text-primary-deep",
              },
              {
                icon: BookOpen,
                title: "Trích dẫn nguồn chính xác",
                body: "Mọi thông tin được gắn trích dẫn (citations) tới văn bản trong kho đã ingest — đối chiếu trực tiếp, không chỉ tóm tắt.",
                iconWrap:
                  "bg-secondary-container/80 border-secondary/10 text-secondary",
              },
              {
                icon: LayoutDashboard,
                title: "Phản hồi đa phương thức",
                body: "Hiển thị kết quả dưới dạng văn bản có cấu trúc, phù hợp câu hỏi về điều khoản và quy trình trong phạm vi giáo dục.",
                iconWrap:
                  "bg-tertiary-container/20 border-tertiary/10 text-tertiary",
              },
              {
                icon: Handshake,
                title: "Cộng tác thông minh",
                body: "AI hỗ trợ định hướng tra cứu và gom ngữ cảnh; người dùng vẫn chịu trách nhiệm đối chiếu văn bản gốc và quy trình nội bộ.",
                iconWrap:
                  "bg-error-container/80 border-error/10 text-error",
              },
            ].map((card) => (
              <div
                key={card.title}
                className="glass-card flex h-full flex-col rounded-3xl border border-white/60 p-8 shadow-lg shadow-surface-variant/50 transition-all duration-300 hover:-translate-y-1.5"
              >
                <div
                  className={`mb-6 flex size-14 items-center justify-center rounded-2xl border shadow-sm ${card.iconWrap}`}
                >
                  <card.icon className="size-7" strokeWidth={2} aria-hidden />
                </div>
                <h3 className="mb-4 text-xl font-bold text-on-background">
                  {card.title}
                </h3>
                <p className="grow text-base leading-relaxed text-on-surface-variant">
                  {card.body}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Deep tech — template */}
        <section
          id="guide"
          className="mx-auto max-w-7xl scroll-mt-24 px-4 py-16 md:px-10"
        >
          <div className="glass-card relative overflow-hidden rounded-3xl border border-white/60 bg-linear-to-br from-surface to-surface-container-low p-10 shadow-xl shadow-primary-deep/10 md:p-16">
            <div
              className="pointer-events-none absolute -right-20 -top-20 size-80 rounded-full bg-primary-container/20 blur-3xl mix-blend-multiply"
              aria-hidden
            />
            <div className="relative z-10 flex flex-col items-center gap-12 md:flex-row">
              <div className="flex-1 space-y-6">
                <div className="inline-flex items-center gap-2 rounded-full bg-primary-container px-3 py-1.5 text-xs font-bold uppercase tracking-widest text-on-primary">
                  Công nghệ lõi
                </div>
                <h2 className="text-3xl font-bold leading-tight text-on-background md:text-4xl">
                  Sức mạnh từ GraphRAG và LLM chuyên biệt
                </h2>
                <p className="text-body-lg leading-relaxed text-on-surface-variant">
                  Luật Giáo dục AI không dùng mô hình “chung chung” cho mọi lĩnh
                  vực luật. Chúng tôi kết hợp kiến trúc GraphRAG với mô hình
                  ngôn ngữ tối ưu cho ngữ cảnh giáo dục Việt Nam.
                </p>
                <div className="flex flex-wrap gap-4 pt-2">
                  <div className="flex items-center gap-2 font-medium text-primary-deep">
                    <CheckCircle2 className="size-5 shrink-0" />
                    GraphRAG
                  </div>
                  <div className="flex items-center gap-2 font-medium text-primary-deep">
                    <CheckCircle2 className="size-5 shrink-0" />
                    Vector + trích dẫn nguồn
                  </div>
                </div>
              </div>
              <div className="w-full flex-1">
                <div className="relative flex aspect-video items-center justify-center overflow-hidden rounded-2xl border border-outline-variant/30 bg-surface-variant shadow-inner">
                  <div
                    className="pointer-events-none absolute inset-0 opacity-[0.12]"
                    style={{
                      backgroundImage: `repeating-linear-gradient(
                        45deg,
                        transparent,
                        transparent 10px,
                        rgb(19 83 216 / 0.08) 10px,
                        rgb(19 83 216 / 0.08) 11px
                      )`,
                    }}
                    aria-hidden
                  />
                  <Network className="relative size-[4.5rem] text-primary-deep/40" strokeWidth={1.25} />
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Trust — template (id=library for nav) */}
        <section
          id="library"
          className="mt-8 scroll-mt-24 border-y border-outline-variant/30 bg-surface-container-low/50 py-16"
        >
          <div className="mx-auto max-w-7xl px-4 md:px-10">
            <div className="grid grid-cols-1 gap-10 divide-outline-variant/30 md:grid-cols-3 md:gap-8 md:divide-x md:divide-y-0">
              <div className="flex items-start gap-5 pt-6 md:pt-0">
                <div className="flex size-14 shrink-0 items-center justify-center rounded-full border border-outline-variant/20 bg-surface text-primary-deep shadow-sm">
                  <Lock className="size-7" strokeWidth={2} aria-hidden />
                </div>
                <div>
                  <h4 className="mb-1 text-lg font-bold text-on-background">
                    Phạm vi dữ liệu rõ
                  </h4>
                  <p className="text-base text-on-surface-variant">
                    Dữ liệu và trả lời được giới hạn trong kho văn bản giáo dục đã
                    ingest.
                  </p>
                </div>
              </div>
              <div className="flex items-start gap-5 border-t border-outline-variant/30 pt-8 md:border-t-0 md:pl-8 md:pt-0">
                <div className="flex size-14 shrink-0 items-center justify-center rounded-full border border-outline-variant/20 bg-surface text-secondary shadow-sm">
                  <Landmark className="size-7" strokeWidth={2} aria-hidden />
                </div>
                <div>
                  <h4 className="mb-1 text-lg font-bold text-on-background">
                    Nguồn gốc chính thống
                  </h4>
                  <p className="text-base text-on-surface-variant">
                    Trích dẫn gắn với văn bản quy phạm trong phạm vụ thu thập.
                  </p>
                </div>
              </div>
              <div className="flex items-start gap-5 border-t border-outline-variant/30 pt-8 md:border-t-0 md:pl-8 md:pt-0">
                <div className="flex size-14 shrink-0 items-center justify-center rounded-full border border-outline-variant/20 bg-surface text-tertiary shadow-sm">
                  <RefreshCw className="size-7" strokeWidth={2} aria-hidden />
                </div>
                <div>
                  <h4 className="mb-1 text-lg font-bold text-on-background">
                    Cập nhật pipeline
                  </h4>
                  <p className="text-base text-on-surface-variant">
                    Nội dung phụ thuộc kho ingest — cập nhật theo chu kỳ thu
                    thập của hệ thống.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* Footer — template structure */}
      <footer className="mt-auto w-full border-t border-outline-variant/30 bg-surface-container-lowest py-16">
        <div className="mx-auto max-w-7xl px-4 md:px-10">
          <div className="mb-12 grid grid-cols-1 gap-12 md:grid-cols-4">
            <div className="flex flex-col gap-4 md:col-span-2">
              <div className="mb-2 flex items-center gap-3">
                <Image
                  src={logoSrc}
                  alt="Luật Giáo dục AI"
                  width={160}
                  height={40}
                  className="h-10 w-auto rounded object-contain"
                />
                <span className="text-xl font-bold text-primary-deep">
                  Luật Giáo dục AI
                </span>
              </div>
              <p className="text-body-md max-w-md text-on-surface-variant">
                Giải pháp tra cứu pháp lý giáo dục với GraphRAG, trích dẫn nguồn
                và minh bạch quy trình — phạm vi giáo dục Việt Nam.
              </p>
            </div>
            <div>
              <h4 className="mb-4 font-bold text-on-background">Sản phẩm</h4>
              <ul className="text-legal-sm space-y-3 text-on-surface-variant">
                <li>
                  <Link href="#features" className="transition-colors hover:text-primary-deep">
                    Tính năng cốt lõi
                  </Link>
                </li>
                <li>
                  <Link href="/register" className="transition-colors hover:text-primary-deep">
                    Đăng ký
                  </Link>
                </li>
                <li>
                  <Link href="/chat" className="transition-colors hover:text-primary-deep">
                    Chat tra cứu
                  </Link>
                </li>
                <li>
                  <Link href="/login" className="transition-colors hover:text-primary-deep">
                    Đăng nhập
                  </Link>
                </li>
              </ul>
            </div>
            <div>
              <h4 className="mb-4 font-bold text-on-background">Hỗ trợ</h4>
              <ul className="text-legal-sm space-y-3 text-on-surface-variant">
                <li>
                  <span className="cursor-not-allowed opacity-60">
                    Điều khoản dịch vụ
                  </span>
                </li>
                <li>
                  <span className="cursor-not-allowed opacity-60">
                    Chính sách bảo mật
                  </span>
                </li>
                <li>
                  <span className="cursor-not-allowed opacity-60">
                    Trung tâm trợ giúp
                  </span>
                </li>
              </ul>
            </div>
          </div>
          <div className="flex flex-col items-center justify-between gap-4 border-t border-outline-variant/30 pt-8 md:flex-row">
            <p className="text-legal-sm text-sm text-on-surface-variant">
              © 2026 Luật Giáo dục AI. Bảo lưu mọi quyền ·{" "}
              <span className="tabular-nums">v0.1.0</span>
            </p>
            <div className="flex gap-4 text-outline">
              <Link href="#" className="transition-colors hover:text-primary-deep" aria-label="Ngôn ngữ">
                <Globe className="size-5" />
              </Link>
              <Link href="#" className="transition-colors hover:text-primary-deep" aria-label="Chia sẻ">
                <Share2 className="size-5" />
              </Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
