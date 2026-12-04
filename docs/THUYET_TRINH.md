# Kịch bản thuyết trình EduRAG (khoảng 12 phút)

## Chuẩn bị trước giờ trình bày

1. Mở Docker Desktop, rồi chạy `./run.ps1 api` và `./run.ps1 web` ở hai terminal.
2. Mở sẵn: web http://localhost:3000 (đã đăng nhập), Langfuse http://localhost:27491,
   Neo4j Browser http://localhost:27474, sơ đồ `docs/diagrams/system-architecture.png`.
3. Hỏi thử một câu để làm nóng hệ thống.
4. Không chạy `./run.ps1 ingest` trước buổi trình bày (xoá và nạp lại dữ liệu).
5. Không chạy đánh giá ngay trước demo: khoá Cohere dùng thử có giới hạn lượt gọi.

## Dàn ý

| Phút | Phần | Nói gì | Trình chiếu |
|---|---|---|---|
| 0–1 | Bài toán | Tra cứu luật khó vì phân cấp, chồng chéo, sửa đổi liên tục | Tiêu đề |
| 1–3 | Kiến trúc | Năm tầng: nạp dữ liệu, lưu trữ, hỏi đáp, truy xuất, quan sát | Sơ đồ |
| 3–5 | Dữ liệu | Crawl theo quan hệ; Chương › Mục › Điều › Khoản › Điểm; chunk cha–con | Sơ đồ ① ② |
| 5–6 | Đồ thị | "Graph-augmented retrieval: đồ thị dựng từ metadata và luật trích xuất theo cấu trúc pháp lý, kiểm chứng được, không tốn token" | Neo4j |
| 6–9 | Demo | Bốn câu hỏi bên dưới | Web |
| 9–11 | Đánh giá | Bảng hit@1: 0,47 → 0,60 → 0,89 → 0,96; nói rõ cách đọc | Báo cáo mục 5 |
| 11–12 | Hạn chế, hướng đi | Corpus nhỏ, điểm câu trả lời do LLM tự chấm | Báo cáo mục 6–7 |

## Demo

| # | Câu hỏi | Điểm cần chỉ ra |
|---|---|---|
| 1 | Hệ thống giáo dục quốc dân gồm những cấp học, trình độ nào theo Luật Giáo dục 2019? | Nêu nội dung đã được Luật 123/2025/QH15 sửa đổi |
| 2 | Nhà giáo có những quyền gì? | Tìm theo ngữ nghĩa, trích dẫn đến Điều, Khoản; có nhiều luật cùng quy định |
| 3 | Điều 42 văn bản 124/2025/QH15 quy định nội dung gì? | Trích dẫn chính xác theo số hiệu |
| 4 | Mức phạt vượt đèn đỏ khi đi xe máy là bao nhiêu? | Từ chối vì ngoài phạm vi |

Sau câu 1, mở Langfuse và xem trace `chat`: định tuyến, công cụ tìm kiếm, lời gọi mô hình, độ trễ, token, và
bước `faithfulness_check` cùng điểm tự kiểm tra (xuất hiện sau câu trả lời vài giây).

Truy vấn Neo4j để trình chiếu đồ thị sửa đổi:

```cypher
MATCH p = (:Article)-[:AMENDS_ARTICLE]->(:Article)<-[:HAS_ARTICLE]-(:Document {doc_number: '43/2019/QH14'})
RETURN p LIMIT 30
```

## Câu hỏi thường gặp

Xem [FAQ_HE_THONG.md](FAQ_HE_THONG.md): RAG, chunking, hybrid, top-k, rerank, precision/recall/MRR, hiệu lực và sửa đổi.

## Phương án dự phòng

- Mất mạng hoặc API lỗi: trình chiếu sơ đồ, `evals/retrieval_report.md` và trace có sẵn trong Langfuse.
- Cohere hết lượt: hệ thống vẫn trả lời bằng thứ tự hybrid.
