import { NextRequest, NextResponse } from "next/server";

/**
 * External web source preview.
 *
 * Fetches an external HTML page server-side and renders a safe, static,
 * read-only preview document for the iframe. We intentionally do NOT proxy
 * and hydrate the source site's full SPA because sites like vbpl.vn are
 * Next.js apps whose client runtime loads private /_next/static chunks from
 * the current origin, which causes 404s and sandbox/CORS issues.
 *
 * Usage: GET /api/proxy/web-preview?url=https://vbpl.vn/...
 */

const ALLOWED_PROTOCOLS = new Set(["http:", "https:"]);
const MAX_BODY_BYTES = 5 * 1024 * 1024;
const HTML_CONTENT_TYPES = ["text/html", "application/xhtml+xml"];
const VBPL_GATEWAY_API = "https://vbpl-bientap-gateway.moj.gov.vn/api";

type VbplDocument = {
  id?: string;
  docNum?: string;
  title?: string;
  issueDate?: string;
  effFrom?: string;
  effTo?: string;
  agencyName?: string;
  organization?: string;
  docType?: { name?: string };
  effStatus?: { name?: string };
  documentContent?: { content?: string };
};

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function decodeBasicEntities(value: string): string {
  return value
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#039;/gi, "'")
    .replace(/&#39;/gi, "'")
    .replace(/&#(\d+);/g, (_match, code) => String.fromCharCode(Number(code)))
    .replace(/&#x([0-9a-f]+);/gi, (_match, code) =>
      String.fromCharCode(Number.parseInt(code, 16))
    );
}

function formatDate(value?: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(date);
}

function extractVbplDocumentId(sourceUrl: URL): string | null {
  if (!/(^|\.)vbpl\.vn$/i.test(sourceUrl.hostname)) return null;
  const match = sourceUrl.pathname.match(/\/van-ban\/chi-tiet\/(?:--)?(\d+)/i);
  return match?.[1] ?? null;
}

async function fetchVbplDocument(sourceUrl: URL): Promise<VbplDocument | null> {
  const id = extractVbplDocumentId(sourceUrl);
  if (!id) return null;

  const response = await fetch(`${VBPL_GATEWAY_API}/qtdc/public/doc/${id}`, {
    headers: {
      "User-Agent":
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
      Accept: "application/json",
      "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
    },
    redirect: "follow",
  });

  if (!response.ok) return null;

  const payload = (await response.json()) as { data?: VbplDocument };
  return payload.data ?? null;
}

function sanitizeContentHtml(html: string): string {
  return html
    .replace(/<script[^>]*>[\s\S]*?<\/script>/gi, "")
    .replace(/<style[^>]*>[\s\S]*?<\/style>/gi, "")
    .replace(/<iframe[^>]*>[\s\S]*?<\/iframe>/gi, "")
    .replace(/<(?:object|embed|link|meta|base)[^>]*>/gi, "")
    .replace(/\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, "")
    .replace(/\s+(?:src|href)\s*=\s*("|')\s*javascript:[\s\S]*?\1/gi, "");
}

function buildMetaRow(label: string, value?: string | null): string {
  if (!value) return "";
  return `<div class="meta-item"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`;
}

function extractFirstMatch(html: string, patterns: RegExp[]): string | null {
  for (const pattern of patterns) {
    const match = html.match(pattern);
    const value = match?.[1]?.trim();
    if (value) return decodeBasicEntities(value);
  }
  return null;
}

function extractTitle(html: string, sourceUrl: URL): string {
  return (
    extractFirstMatch(html, [
      /<meta[^>]+property=["']og:title["'][^>]+content=["']([^"']+)["'][^>]*>/i,
      /<meta[^>]+content=["']([^"']+)["'][^>]+property=["']og:title["'][^>]*>/i,
      /<title[^>]*>([\s\S]*?)<\/title>/i,
      /<h1[^>]*>([\s\S]*?)<\/h1>/i,
    ]) ?? sourceUrl.href
  );
}

function extractDescription(html: string): string | null {
  return extractFirstMatch(html, [
    /<meta[^>]+name=["']description["'][^>]+content=["']([^"']+)["'][^>]*>/i,
    /<meta[^>]+content=["']([^"']+)["'][^>]+name=["']description["'][^>]*>/i,
    /<meta[^>]+property=["']og:description["'][^>]+content=["']([^"']+)["'][^>]*>/i,
    /<meta[^>]+content=["']([^"']+)["'][^>]+property=["']og:description["'][^>]*>/i,
  ]);
}

function normalizeText(value: string): string {
  return decodeBasicEntities(value)
    .replace(/\\u003c/gi, "<")
    .replace(/\\u003e/gi, ">")
    .replace(/\\u0026/gi, "&")
    .replace(/\\n/g, "\n")
    .replace(/\\r/g, "\n")
    .replace(/\\t/g, " ")
    .replace(/\\"/g, '"')
    .replace(/\s+/g, " ")
    .trim();
}

function extractVisibleText(html: string): string {
  const body = html.match(/<body[^>]*>([\s\S]*?)<\/body>/i)?.[1] ?? html;
  const withoutNonContent = body
    .replace(/<script[^>]*>[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[^>]*>[\s\S]*?<\/style>/gi, " ")
    .replace(/<noscript[^>]*>[\s\S]*?<\/noscript>/gi, " ")
    .replace(/<svg[^>]*>[\s\S]*?<\/svg>/gi, " ")
    .replace(/<[^>]+>/g, " ");

  return normalizeText(withoutNonContent);
}

function extractSerializedVietnameseText(html: string): string {
  // vbpl.vn embeds useful labels/content in Next.js RSC script payloads. This
  // fallback extracts human-ish Vietnamese text fragments without executing JS.
  const scriptText = Array.from(html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/gi))
    .map((match) => match[1] ?? "")
    .join(" ");

  const candidates = Array.from(
    scriptText.matchAll(/"([^"\\]*(?:\\.[^"\\]*)*)"/g)
  )
    .map((match) => normalizeText(match[1] ?? ""))
    .filter((text) => {
      if (text.length < 18 || text.length > 500) return false;
      if (/^(static\/|\/_next\/|https?:|\$|[a-zA-Z0-9_-]+\.js)/.test(text)) {
        return false;
      }
      return /[À-ỹ]/.test(text) || /văn bản|pháp luật|ngày|cơ quan/i.test(text);
    });

  return Array.from(new Set(candidates)).join("\n\n");
}

const PREVIEW_DOCUMENT_STYLES = String.raw`
  :root {
    color-scheme: light;
    --preview-bg: #f8fafc;
    --preview-card: #ffffff;
    --preview-border: #e2e8f0;
    --preview-text: #0f172a;
    --preview-muted: #475569;
    --preview-soft: #f1f5f9;
    --preview-link: #2563eb;
  }

  * { box-sizing: border-box; }

  body {
    margin: 0;
    background: var(--preview-bg);
    color: var(--preview-text);
    font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    line-height: 1.65;
  }

  .wrap {
    max-width: 960px;
    margin: 0 auto;
    padding: 16px 14px 24px;
  }

  .card {
    overflow: hidden;
    border: 1px solid var(--preview-border);
    border-radius: 16px;
    background: var(--preview-card);
    box-shadow: 0 10px 30px rgb(15 23 42 / 8%);
  }

  .header {
    padding: 18px 20px;
    border-bottom: 1px solid var(--preview-border);
  }

  h1 {
    margin: 0 0 8px;
    font-size: clamp(18px, 2.4vw, 22px);
    line-height: 1.35;
  }

  .url {
    overflow-wrap: anywhere;
    color: var(--preview-link);
    font-size: 13px;
  }

  .desc {
    margin: 14px 0 0;
    color: var(--preview-muted);
  }

  .meta {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 10px;
    padding: 0 20px 16px;
    border-bottom: 1px solid var(--preview-border);
  }

  .meta-item {
    border-radius: 12px;
    background: var(--preview-bg);
    padding: 10px 12px;
  }

  .meta-item span {
    display: block;
    margin-bottom: 3px;
    color: #64748b;
    font-size: 12px;
  }

  .meta-item strong {
    color: var(--preview-text);
    font-size: 14px;
    font-weight: 650;
  }

  .body {
    overflow-wrap: anywhere;
    padding: 18px 20px 22px;
  }

  .body :is(table) {
    width: 100%;
    border-collapse: collapse;
  }

  .body :is(td, th) {
    vertical-align: top;
    padding: 4px 6px;
  }

  .body p { margin: 0 0 0.8em; }
  .body div { max-width: 100%; }

  .toolbar {
    padding: 12px 20px;
    border-top: 1px solid var(--preview-border);
    background: var(--preview-soft);
    color: var(--preview-muted);
    font-size: 13px;
  }

  @media (max-width: 640px) {
    .wrap { padding: 10px 8px 16px; }
    .header { padding: 14px; }
    .body { padding: 14px 14px 18px; }
    .meta { grid-template-columns: 1fr; padding: 0 14px 14px; }
    .toolbar { padding: 10px 14px; }
  }
`;

function buildPreviewHtml(
  sourceUrl: URL,
  html: string,
  vbplDocument?: VbplDocument | null
): string {
  const title = vbplDocument?.title ?? extractTitle(html, sourceUrl);
  const description =
    vbplDocument?.docNum || vbplDocument?.docType?.name
      ? [vbplDocument.docType?.name, vbplDocument.docNum]
          .filter(Boolean)
          .join(" · ")
      : extractDescription(html);
  const apiContent = vbplDocument?.documentContent?.content;
  const visibleText = apiContent ? "" : extractVisibleText(html);
  const fallbackText =
    apiContent || visibleText.length > 160 ? "" : extractSerializedVietnameseText(html);
  const text = visibleText.length > 160 ? visibleText : fallbackText;

  const content = apiContent
    ? sanitizeContentHtml(apiContent)
    : escapeHtml(
        text ||
          "Không trích xuất được nội dung văn bản từ trang nguồn. Vui lòng mở nguồn gốc trong tab mới để xem đầy đủ."
      );

  const metaRows = vbplDocument
    ? [
        buildMetaRow("Số hiệu", vbplDocument.docNum),
        buildMetaRow("Loại văn bản", vbplDocument.docType?.name),
        buildMetaRow("Cơ quan", vbplDocument.agencyName ?? vbplDocument.organization),
        buildMetaRow("Ngày ban hành", formatDate(vbplDocument.issueDate)),
        buildMetaRow("Ngày hiệu lực", formatDate(vbplDocument.effFrom)),
        buildMetaRow("Tình trạng", vbplDocument.effStatus?.name),
      ].join("")
    : "";

  return `<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>${escapeHtml(title)}</title>
  <style>${PREVIEW_DOCUMENT_STYLES}</style>
</head>
<body>
  <main class="wrap">
    <article class="card">
      <header class="header">
        <h1>${escapeHtml(title)}</h1>
        <div class="url">${escapeHtml(sourceUrl.href)}</div>
        ${description ? `<p class="desc">${escapeHtml(description)}</p>` : ""}
      </header>
      ${metaRows ? `<section class="meta">${metaRows}</section>` : ""}
      <section class="body">${content}</section>
      <footer class="toolbar">
        <span>Bản xem trước tĩnh, không chạy JavaScript của trang nguồn.</span>
      </footer>
    </article>
  </main>
</body>
</html>`;
}

export async function GET(request: NextRequest) {
  const targetUrl = request.nextUrl.searchParams.get("url");

  if (!targetUrl) {
    return NextResponse.json(
      { error: "Missing 'url' query parameter" },
      { status: 400 }
    );
  }

  let parsedUrl: URL;
  try {
    parsedUrl = new URL(targetUrl);
  } catch {
    return NextResponse.json({ error: "Invalid URL" }, { status: 400 });
  }

  if (!ALLOWED_PROTOCOLS.has(parsedUrl.protocol)) {
    return NextResponse.json(
      { error: "Only http and https URLs are allowed" },
      { status: 400 }
    );
  }

  try {
    const response = await fetch(parsedUrl.href, {
      headers: {
        "User-Agent":
          "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        Accept: "text/html,application/xhtml+xml,*/*",
        "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
      },
      redirect: "follow",
    });

    if (!response.ok) {
      return NextResponse.json(
        { error: `Failed to fetch: ${response.status} ${response.statusText}` },
        { status: response.status }
      );
    }

    const contentType = response.headers.get("content-type") || "";
    const isHtml = HTML_CONTENT_TYPES.some((type) =>
      contentType.toLowerCase().includes(type)
    );

    if (!isHtml) {
      const body = await response.arrayBuffer();
      const headers = new Headers({
        "Cache-Control": "public, max-age=300",
      });
      if (contentType) headers.set("Content-Type", contentType);
      return new NextResponse(body, { status: response.status, headers });
    }

    const rawBytes = await response.arrayBuffer();
    if (rawBytes.byteLength > MAX_BODY_BYTES) {
      return NextResponse.json(
        { error: "Response too large to preview" },
        { status: 413 }
      );
    }

    const sourceHtml = new TextDecoder("utf-8", { fatal: false }).decode(rawBytes);
    const vbplDocument = await fetchVbplDocument(parsedUrl);
    const previewHtml = buildPreviewHtml(parsedUrl, sourceHtml, vbplDocument);

    return new NextResponse(previewHtml, {
      status: 200,
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=300",
        "Content-Security-Policy":
          "default-src 'none'; style-src 'unsafe-inline'; img-src data: https:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
        "X-Frame-Options": "SAMEORIGIN",
      },
    });
  } catch (error) {
    console.error(`[web-preview] Error fetching ${targetUrl}:`, error);
    return NextResponse.json(
      { error: "Failed to fetch external content" },
      { status: 502 }
    );
  }
}
