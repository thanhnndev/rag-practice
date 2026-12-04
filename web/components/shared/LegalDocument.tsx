"use client";

import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import { Loader2 } from "lucide-react";

interface LegalDocumentData {
  title: string;
  doc_type: string | null;
  doc_number: string | null;
  issue_date: string | null;
  effective_date: string | null;
  expiry_date: string | null;
  issuer: string | null;
  status: string | null;
  content_md: string | null;
}

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; document: LegalDocumentData };

const META: Array<[keyof LegalDocumentData, string]> = [
  ["doc_number", "Số hiệu"],
  ["doc_type", "Loại văn bản"],
  ["issuer", "Cơ quan ban hành"],
  ["issue_date", "Ngày ban hành"],
  ["effective_date", "Ngày hiệu lực"],
  ["expiry_date", "Ngày hết hiệu lực"],
  ["status", "Tình trạng"],
];

/** Full text of an ingested document, read from the system's own database. */
export function LegalDocument({ id }: { id: string }) {
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });
    fetch(`/api/proxy/api/documents/${encodeURIComponent(id)}`, {
      credentials: "include",
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          setState({
            status: "error",
            message:
              response.status === 404
                ? "Văn bản này chưa được nạp toàn văn vào hệ thống."
                : "Không tải được văn bản. Vui lòng thử lại.",
          });
          return;
        }
        setState({ status: "ready", document: await response.json() });
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setState({ status: "error", message: "Không kết nối được máy chủ." });
        }
      });
    return () => controller.abort();
  }, [id]);

  if (state.status !== "ready") {
    return (
      <div className="flex min-h-48 items-center justify-center gap-2 px-6 text-center text-sm text-muted-foreground" role="status">
        {state.status === "loading" ? (
          <>
            <Loader2 className="size-5 animate-spin text-primary" aria-hidden />
            Đang tải văn bản…
          </>
        ) : (
          state.message
        )}
      </div>
    );
  }

  const { document } = state;
  return (
    <article className="mx-auto w-full max-w-3xl px-4 py-5">
      <h1 className="text-lg font-semibold leading-snug text-foreground">{document.title}</h1>
      <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
        {META.map(([key, label]) =>
          document[key] ? (
            <div key={key} className="rounded-xl bg-muted px-3 py-2">
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="text-sm font-medium text-foreground">{document[key]}</dd>
            </div>
          ) : null
        )}
      </dl>
      <div className="mt-5 text-[15px] leading-7 text-foreground wrap-break-word [&_h1]:mt-5 [&_h1]:font-semibold [&_h2]:mt-5 [&_h2]:font-semibold [&_h3]:mt-4 [&_h3]:font-semibold [&_p]:my-2">
        <ReactMarkdown>{document.content_md ?? ""}</ReactMarkdown>
      </div>
      <p className="mt-6 border-t border-border pt-3 text-xs text-muted-foreground">
        Nội dung lấy từ bộ dữ liệu đã nạp vào hệ thống. Vui lòng đối chiếu với văn bản chính thức khi áp dụng.
      </p>
    </article>
  );
}
