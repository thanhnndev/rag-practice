"use client";

import React from "react";
import {
  BadgeCheck,
  GitCompareArrows,
  Search,
  UserPlus,
  CalendarDays,
} from "lucide-react";

interface WelcomeScreenProps {
  onSuggestionClick: (prompt: string) => void;
  /** Phần hiển thị sau "Xin chào," — ví dụ tên từ email */
  greetingName?: string | null;
}

type PromptTone = "primary" | "secondary" | "tertiary" | "primaryFixed";

const SUGGESTED_PROMPTS: Array<{
  title: string;
  description: string;
  prompt: string;
  tone: PromptTone;
  Icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}> = [
  {
    title: "Tra cứu quy chế đào tạo đại học 2024",
    description:
      "Tìm kiếm các điểm mới và quy định chi tiết trong quy chế hiện hành.",
    prompt:
      "Tra cứu quy chế đào tạo đại học 2024: các điểm mới và quy định chi tiết.",
    tone: "primary",
    Icon: Search,
  },
  {
    title: "Thủ tục bổ nhiệm giảng viên",
    description:
      "Hướng dẫn tiêu chuẩn và quy trình xét duyệt hồ sơ theo văn bản hiện hành.",
    prompt:
      "Thủ tục và điều kiện bổ nhiệm giảng viên theo quy định giáo dục Việt Nam.",
    tone: "secondary",
    Icon: UserPlus,
  },
  {
    title: "Quy định về nghỉ phép năm 2026",
    description:
      "Chế độ nghỉ ngơi và đãi ngộ cho cán bộ, giảng viên theo khung pháp lý.",
    prompt:
      "Quy định về nghỉ phép và chế độ cho cán bộ giáo dục năm 2026.",
    tone: "tertiary",
    Icon: CalendarDays,
  },
  {
    title: "So sánh các thông tư mới nhất",
    description:
      "Phân tích khác biệt giữa thông tư cũ và mới một cách có cấu trúc.",
    prompt:
      "So sánh các thông tư mới nhất về giáo dục với bản trước — nêu khác biệt chính.",
    tone: "primaryFixed",
    Icon: GitCompareArrows,
  },
];

const toneIconWrap: Record<PromptTone, string> = {
  primary: "bg-primary/10 text-primary group-hover:scale-110",
  secondary: "bg-secondary/10 text-secondary group-hover:scale-110",
  tertiary: "bg-tertiary/10 text-tertiary group-hover:scale-110",
  primaryFixed:
    "bg-primary-fixed-dim/30 text-primary group-hover:scale-110",
};

export function WelcomeScreen({
  onSuggestionClick,
  greetingName,
}: WelcomeScreenProps) {
  const name = greetingName?.trim();
  const headline = name ? `Xin chào, ${name}!` : "Xin chào!";
  return (
    <div className="relative flex w-full min-w-0 max-w-full flex-col">
      {/* Clip decorative blurs so they never widen the scroll container (negative % + blur extends layout box). */}
      <div
        className="pointer-events-none absolute inset-0 overflow-hidden"
        aria-hidden
      >
        <div className="absolute left-[-5%] top-[-8%] h-[38%] w-[40%] rounded-full bg-primary/10 blur-[100px]" />
        <div className="absolute bottom-[-10%] right-[-5%] h-[42%] w-[48%] rounded-full bg-secondary-container/20 blur-[110px]" />
      </div>

      <div className="relative mx-auto flex w-full min-w-0 max-w-4xl flex-col items-center px-4 py-8 pb-12 md:px-6 md:py-10 md:pb-14">
        <div className="mb-10 flex flex-col items-center text-center md:mb-12">
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-secondary-container/40 bg-secondary-container/30 px-4 py-1.5 text-on-secondary-container backdrop-blur-md">
            <BadgeCheck className="size-4 shrink-0" aria-hidden />
            <span className="text-label-caps font-semibold uppercase tracking-wider">
              Chuyên môn: Bộ Giáo dục & Đào tạo
            </span>
          </div>
          <h1 className="text-display-lg font-bold text-on-surface max-md:text-headline-xl-mobile">
            {headline}
          </h1>
          <p className="font-body-lg mt-4 max-w-2xl text-body-lg text-on-surface-variant">
            EduLaw AI sẵn sàng hỗ trợ bạn tra cứu, phân tích và giải đáp các vấn
            đề liên quan đến Luật Giáo dục Việt Nam — có trích dẫn nguồn, không
            thay cho tư vấn pháp lý.
          </p>
        </div>

        <div className="grid w-full max-w-4xl grid-cols-1 gap-6 md:grid-cols-2">
          {SUGGESTED_PROMPTS.map(
            ({ title, description, prompt, tone, Icon }, i) => (
              <button
                key={`${i}-${title}`}
                type="button"
                onClick={() => onSuggestionClick(prompt)}
                className="glass-card group rounded-2xl p-6 text-left transition-transform duration-300 hover:-translate-y-1"
              >
                <div
                  className={`mb-4 flex size-10 items-center justify-center rounded-full transition-transform ${toneIconWrap[tone]}`}
                >
                  <Icon className="size-5" strokeWidth={2} />
                </div>
                <h3 className="font-body-lg text-body-lg font-semibold text-on-surface">
                  {title}
                </h3>
                <p className="font-legal-sm text-legal-sm mt-2 text-on-surface-variant">
                  {description}
                </p>
              </button>
            )
          )}
        </div>

        <p className="font-legal-sm mt-10 max-w-2xl text-center text-[12px] text-on-surface-variant/70">
          EduLaw AI có thể đưa ra thông tin chưa hoàn toàn chính xác. Vui lòng
          kiểm chứng lại với văn bản quy phạm pháp luật gốc.
        </p>
      </div>
    </div>
  );
}
