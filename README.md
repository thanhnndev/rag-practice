# EduRAG — Hỏi đáp pháp luật giáo dục Việt Nam

Advanced RAG theo cấu trúc pháp luật: Chương › Mục › Điều › Khoản › Điểm, tìm lai dense + BM25, rerank,
mở rộng theo đồ thị sửa đổi, bổ sung. Trả lời có trích dẫn; theo dõi bằng Langfuse. Demo chạy trên máy cá nhân.

![Kiến trúc](docs/diagrams/system-architecture.png)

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
