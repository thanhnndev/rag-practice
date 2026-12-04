"""Draw the system architecture diagram (SVG).

Run: uv run python docs/diagrams/build_diagram.py
PNG: cd web && bun -e "require('sharp')('../docs/diagrams/system-architecture.svg',{density:144}).png().toFile('../docs/diagrams/system-architecture.png')"
"""
from pathlib import Path
from xml.sax.saxutils import escape

W, H = 1600, 1180
parts: list[str] = []


def text(x, y, value, size=15, weight=400, color="#1f2937", anchor="middle"):
    parts.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" '
                 f'text-anchor="{anchor}">{escape(value)}</text>')


def band(x, y, w, h, title, fill, stroke, title_x=20):
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{stroke}"/>')
    text(x + title_x, y + 30, title, 18, 700, stroke, "start")


def box(x, y, w, h, title, lines=(), stroke="#475569", fill="#ffffff"):
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
    top = y + (h - (22 + 19 * len(lines))) / 2 + 17
    text(x + w / 2, top, title, 15.5, 700)
    for index, line in enumerate(lines, 1):
        text(x + w / 2, top + 3 + 19 * index, line, 13, 400, "#475569")


def arrow(points, label="", at=None, dashed=False):
    path = "M" + " L".join(f"{x},{y}" for x, y in points)
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    parts.append(f'<path d="{path}" fill="none" stroke="#334155" stroke-width="1.8" marker-end="url(#a)"{dash}/>')
    if label:
        text(*at, label, 12.5, 600, "#334155")


text(W / 2, 40, "EduRAG — Kiến trúc hệ thống hỏi đáp pháp luật giáo dục Việt Nam", 26, 700, "#0f172a")

# 1. ingestion
band(20, 65, 1560, 215, "① Nạp dữ liệu (offline)", "#eff6ff", "#1d4ed8")
steps = [
    ("Dataset HuggingFace", ["vietnamese-legal-documents", "metadata · nội dung · quan hệ"]),
    ("Crawl liên kết", ["Luật giáo dục làm gốc,", "mở rộng theo quan hệ"]),
    ("Parser pháp luật", ["Chương › Mục › Điều ›", "Khoản › Điểm; câu sửa đổi"]),
    ("Chunk theo cấu trúc", ["17 văn bản · 626 điều", "1.100 chunk + ngày, hiệu lực"]),
    ("Embedding + BM25", ["text-embedding-3-small", "1536 chiều + sparse BM25"]),
]
for i, (title, lines) in enumerate(steps):
    x = 45 + i * 308
    box(x, 130, 270, 100, title, lines, "#1d4ed8")
    if i:
        arrow([(x - 38, 180), (x - 3, 180)])
text(800, 262, "Mỗi chunk mang breadcrumb đầy đủ vị trí; Điều là đơn vị cha, nhóm Khoản là đơn vị con", 13.5, 400, "#1d4ed8")

# 2. storage
band(20, 305, 1560, 190, "② Lưu trữ (Docker, chỉ mở trên 127.0.0.1)", "#f0fdf4", "#15803d")
box(90, 355, 420, 115, "Qdrant — vector store", ["1.100 điểm: dense + BM25", "payload: số hiệu, Điều, ngày hiệu lực, tình trạng"], "#15803d")
box(590, 355, 420, 115, "PostgreSQL", ["vbpl_db (văn bản) · legal_articles (Điều)", "người dùng · phiên chat · phản hồi"], "#15803d")
box(1090, 355, 440, 115, "Neo4j — đồ thị pháp luật", ["945 quan hệ văn bản: căn cứ, hướng dẫn,", "sửa đổi, thay thế, bãi bỏ · 58 sửa đổi cấp Điều"], "#15803d")
arrow([(1412, 230), (1412, 292), (470, 292), (470, 352)])
arrow([(800, 292), (800, 352)])
arrow([(1310, 292), (1310, 352)])

# 3. online
band(20, 520, 1560, 195, "③ Hỏi đáp trực tuyến", "#fff7ed", "#c2410c")
online = [
    (45, 180, "Người dùng", ["trình duyệt"]),
    (265, 230, "Web Next.js :3000", ["chat, trang quản trị"]),
    (535, 240, "API FastAPI :27480", ["JWT · rate limit", "chống prompt injection"]),
    (815, 250, "Router truy vấn", ["phân loại ý định", "từ chối ngoài phạm vi"]),
    (1105, 440, "Agent Pydantic AI + DeepSeek (deepseek-flash)", ["gọi tool search_legal_knowledge", "trả lời kèm trích dẫn: số hiệu, Điều, Khoản"]),
]
for i, (x, w, title, lines) in enumerate(online):
    box(x, 575, w, 105, title, lines, "#c2410c")
    if i:
        arrow([(x - 40, 627), (x - 3, 627)])
text(520, 704, "Phản hồi dạng streaming (SSE): token · tool_call · done", 13.5, 600, "#c2410c")

# 4. retrieval
band(20, 740, 1560, 215, "④ Advanced RAG theo cấu trúc pháp luật (tool search_legal_knowledge)", "#faf5ff", "#7e22ce", title_x=340)
rag = [
    ("1. Phân tích truy vấn", ["số hiệu / tên luật + năm", "số Điều · thời điểm áp dụng"]),
    ("2. Hybrid search", ["dense + BM25, hợp nhất RRF", "lọc ghim theo trích dẫn"]),
    ("3. Rerank", ["Cohere rerank-v4.0-fast", "30+ ứng viên → top"]),
    ("4. Mở rộng cha–con", ["chunk (Khoản) → toàn bộ", "Điều từ PostgreSQL"]),
    ("5. Mở rộng đồ thị", ["nội dung sửa đổi bổ sung,", "quan hệ & tình trạng hiệu lực"]),
]
for i, (title, lines) in enumerate(rag):
    x = 45 + i * 308
    box(x, 815, 270, 100, title, lines, "#7e22ce")
    if i:
        arrow([(x - 38, 865), (x - 3, 865)])
arrow([(1230, 680), (1230, 732), (180, 732), (180, 812)], "truy vấn", (700, 727))
arrow([(1500, 815), (1500, 683)], "ngữ cảnh", (1462, 755))
text(800, 940, "Truy vấn dữ liệu: bước 2 đọc Qdrant · bước 4 đọc PostgreSQL · bước 5 đọc Neo4j", 13.5, 400, "#7e22ce")

# 5. observability & evaluation
band(20, 980, 1560, 180, "⑤ Quan sát và đánh giá", "#f8fafc", "#0f766e")
box(90, 1030, 420, 105, "Langfuse self-hosted :27491", ["một trace cho mỗi câu hỏi · token · độ trễ", "tự kiểm tra faithfulness · phản hồi"], "#0f766e")
box(590, 1030, 420, 105, "Golden set", ["50 câu: ngữ nghĩa · trích dẫn ·", "sửa đổi · ngoài phạm vi"], "#0f766e")
box(1090, 1030, 440, 105, "Retrieval eval (45 câu, cấp Điều)", ["hit@1: dense 0,47 → hybrid 0,60", "→ pháp lý 0,89 → rerank 0,96"], "#0f766e")
arrow([(1012, 1082), (1087, 1082)])

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
       'font-family="Segoe UI, Arial, sans-serif"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" '
       'markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#334155"/></marker></defs>'
       f'<rect width="{W}" height="{H}" fill="#ffffff"/>' + "".join(parts) + "</svg>")
Path(__file__).with_name("system-architecture.svg").write_text(svg, encoding="utf-8")
