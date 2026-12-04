# EduRAG — Hỏi đáp pháp luật giáo dục Việt Nam

> **Graph-augmented retrieval:** đồ thị được dựng từ metadata và luật trích xuất theo cấu trúc pháp lý,
> nên kiểm chứng được và không tốn token.

Advanced RAG theo cấu trúc pháp luật: Chương › Mục › Điều › Khoản › Điểm, tìm lai dense + BM25, rerank,
mở rộng theo đồ thị sửa đổi, bổ sung. Trả lời có trích dẫn; theo dõi bằng Langfuse. Demo chạy trên máy cá nhân.

![Kiến trúc](docs/diagrams/system-architecture.png)

## Luồng chuẩn

### 1. Nạp dữ liệu (offline, `./run.ps1 ingest`)

| Bước | Việc làm | Mã nguồn |
|---|---|---|
| Thu thập | Bộ dữ liệu Hugging Face `th1nhng0/vietnamese-legal-documents` (từ vbpl.vn); mở rộng từ các Luật giáo dục theo quan hệ | `src/ingest/crawl.py` |
| Phân tích cấu trúc | Chương › Mục › Điều › Khoản › Điểm; chunk cha–con; nhận câu lệnh sửa đổi | `src/ingest/legal_parser.py` |
| Lưu trữ | Qdrant (dense + BM25), PostgreSQL (văn bản, Điều), Neo4j (đồ thị) | `src/ingest/pipeline.py` |

### 2. Hỏi đáp (online)

```text
Câu hỏi
 └─ Chống prompt injection → Router phân loại ý định (ngoài phạm vi thì từ chối)
     └─ Agent Pydantic AI gọi search_legal_knowledge
         1. Phân tích truy vấn: số hiệu, tên luật, Điều, thời điểm
         2. Hybrid search: dense + BM25, hợp nhất RRF
         3. Cohere rerank
         4. Mở rộng cha–con: chunk → toàn bộ Điều
         5. Mở rộng đồ thị: nội dung sửa đổi, quan hệ, hiệu lực
     └─ DeepSeek trả lời dạng streaming, trích dẫn Điều, Khoản; mở nguồn xem toàn văn
     └─ Tự kiểm tra chạy nền: LLM chấm faithfulness, ghi điểm vào Langfuse
```

Mỗi câu hỏi là **một trace** trong Langfuse, gốc `chat`: `guardrail_and_routing`, `agent_stream`
(truy xuất, gọi mô hình) và `faithfulness_check`.

### 3. Cách lấy quan hệ trong đồ thị

Không dùng LLM để trích xuất quan hệ.

| Lớp | Kỹ thuật | Quan hệ (số cạnh hiện có) |
|---|---|---|
| Trong văn bản | Parser theo cấu trúc pháp lý | `HAS_ARTICLE` 626, `HAS_CLAUSE` 2.306, `IN_ARTICLE` 1.100 |
| Giữa văn bản | Metadata quan hệ của bộ dữ liệu, quy về 6 loại; cạnh đi từ văn bản mới sang cũ | `BASED_ON` 575, `GUIDES` 179, `AMENDS` 49, `REPLACES` 49, `REVOKES` 49, `REFERENCES` 44 |
| Giữa các Điều | Regex trên câu lệnh sửa đổi, bỏ qua phần trích trong ngoặc kép | `AMENDS_ARTICLE`: sửa đổi, bổ sung 29; bãi bỏ 25; bổ sung 2 |

Hạn chế: quan hệ cấp Điều chỉ có khi cả hai văn bản đã nạp; câu viết khác mẫu có thể bị sót; độ chính xác
trích xuất chưa được đo riêng.

### 4. Đánh giá

| Loại | Khi nào | Nội dung |
|---|---|---|
| Retrieval eval | Thủ công | hit@k, MRR trên golden set |
| Answer eval | Thủ công | Đúng Điều, trích dẫn, văn bản sửa đổi; LLM chấm correctness, faithfulness |
| Tự kiểm tra | Mỗi câu trả lời có truy xuất | LLM chấm faithfulness (0 / 0,5 / 1) kèm lý do; xem ở mục Scores trong Langfuse |

Tự kiểm tra chỉ ghi nhận, không sửa hay chặn câu trả lời, và dùng cùng mô hình để chấm. Tốn thêm một lượt gọi
mỗi câu; tắt bằng `SELF_CHECK_ENABLED=false` trong `.env`.

## Cài đặt (Windows)

Cần: Docker Desktop, [uv](https://docs.astral.sh/uv/), [bun](https://bun.sh), PowerShell 7.

```powershell
./run.ps1 setup
```

Điền `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `COHERE_API_KEY` vào `.env`, rồi nạp dữ liệu (một lần):

```powershell
./run.ps1 ingest
```

Chạy API và web (bản production), mỗi lệnh một terminal:

```powershell
./run.ps1 api
```

```powershell
./run.ps1 web
```

| Dịch vụ | Địa chỉ | Đăng nhập |
|---|---|---|
| Web | http://localhost:3000 | `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` trong `.env` |
| API docs | http://localhost:27480/docs | |
| Langfuse | http://localhost:27491 | như tài khoản web |
| Neo4j Browser | http://localhost:27474 | Connect URL `bolt://localhost:27487`, user `neo4j`, `NEO4J_PASSWORD` |
| Qdrant | http://localhost:27453/dashboard | |

Mật khẩu mặc định đơn giản, chỉ dùng để demo trên máy cá nhân.

## Kiểm thử và đánh giá

```powershell
./run.ps1 test
```

```powershell
uv run python -m src.eval.retrieval_eval
```

```powershell
uv run python -m src.eval.answer_eval
```

Golden set và báo cáo nằm trong `evals/`.

## Tài liệu

- [Báo cáo dự án](docs/BAO_CAO.md)
- [Kịch bản thuyết trình](docs/THUYET_TRINH.md)
- [FAQ hệ thống](docs/FAQ_HE_THONG.md)
- [Hướng dẫn cho coding agent](AGENTS.md)
