# Báo cáo dự án EduRAG

Hệ thống hỏi đáp pháp luật giáo dục Việt Nam bằng Advanced RAG, chạy demo trên máy cá nhân (Windows 11).

![Sơ đồ kiến trúc](diagrams/system-architecture.png)

## 1. Bài toán

Văn bản pháp luật giáo dục nhiều, phân cấp và thay đổi liên tục. Người tra cứu cần biết: quy định nằm ở
Điều, Khoản nào; còn hiệu lực không; đã bị văn bản nào sửa đổi, bổ sung, thay thế. RAG thông thường (cắt
đoạn theo độ dài rồi tìm bằng embedding) không trả lời được các câu hỏi này.

## 2. Công nghệ

| Thành phần | Lựa chọn |
|---|---|
| Giao diện | Next.js 16, React 19 |
| API | FastAPI (Python 3.12, quản lý bằng uv) |
| Agent | Pydantic AI, mô hình DeepSeek `deepseek-flash` |
| Embedding | OpenAI `text-embedding-3-small` (1536 chiều) |
| Rerank | Cohere `rerank-v4.0-fast` (khoá dùng thử) |
| Vector store | Qdrant: dense + sparse BM25, hợp nhất bằng RRF |
| Đồ thị | Neo4j |
| Cơ sở dữ liệu | PostgreSQL 18 |
| Quan sát | Langfuse self-hosted |
| Hạ tầng | Docker Compose, mọi cổng chỉ mở trên 127.0.0.1 |

Vì sao Pydantic AI thay cho LangGraph: luồng ở đây là một agent với một công cụ tìm kiếm, không cần đồ thị
trạng thái; mã gốc cũng chưa dùng LangGraph. Tracing dùng Langfuse vì tự host miễn phí được, còn tự host
Logfire cần gói Enterprise.

## 3. Dữ liệu

Nguồn: bộ dữ liệu `th1nhng0/vietnamese-legal-documents` trên HuggingFace.

1. **Chọn văn bản theo quan hệ:** lấy các Luật về giáo dục làm gốc, mở rộng sang văn bản hướng dẫn, sửa đổi,
   thay thế, bãi bỏ chúng. Kết quả crawl: 150 văn bản, 410 văn bản tham chiếu (chỉ metadata), 1.493 quan hệ.
2. **Nạp theo ngân sách ~1.100 chunk để tiết kiệm token:** 17 văn bản, 626 điều, 1.100 chunk (khoảng 1,2 triệu ký tự).

Trong 17 văn bản có Luật Giáo dục 43/2019/QH14, Luật sửa đổi 123/2025/QH15, Luật Nhà giáo 73/2025/QH15,
Luật Giáo dục đại học (125/2025, 34/2018, 08/2012), Luật Giáo dục nghề nghiệp (124/2025, 74/2014) cùng một số
nghị định và thông tư.

### 3.1. Mô hình hoá theo chuẩn pháp luật

- **Phân cấp:** Văn bản › Phần/Chương › Mục › Điều › Khoản › Điểm.
- **Cha–con:** Điều là đơn vị cha; chunk là cả Điều ngắn hoặc nhóm Khoản liên tiếp, mang đầy đủ đường dẫn vị trí.
- **Văn bản sửa đổi:** nội dung trích trong dấu “…” được giữ trong điều sửa đổi, không bị hiểu nhầm là điều mới.
- **Metadata:** loại, số hiệu, thứ bậc pháp lý, cơ quan ban hành, ngày ban hành, ngày hiệu lực, tình trạng.
- **Đồ thị:** `HAS_ARTICLE`, `HAS_CLAUSE`, `IN_ARTICLE`; giữa văn bản có `BASED_ON`, `REFERENCES`, `GUIDES`,
  `AMENDS`, `REPLACES`, `REVOKES` (945 quan hệ); giữa các điều có `AMENDS_ARTICLE` (58 quan hệ).

## 4. Quy trình truy xuất

| Bước | Việc làm |
|---|---|
| 1. Phân tích truy vấn | Nhận ra số hiệu, tên luật và năm, số Điều, thời điểm áp dụng |
| 2. Hybrid search | Dense + BM25 (âm tiết và cặp âm tiết tiếng Việt), hợp nhất RRF; ghim điều được trích dẫn |
| 3. Rerank | Cohere xếp lại ứng viên |
| 4. Mở rộng cha–con | Từ chunk lấy toàn bộ Điều |
| 5. Mở rộng đồ thị | Kèm nội dung sửa đổi, bổ sung và quan hệ giữa các văn bản |

Ví dụ: hỏi về Điều 6 Luật Giáo dục 2019, hệ thống trả nguyên Điều 6 **kèm** nội dung đã được Luật
123/2025/QH15 sửa đổi (hiệu lực 01/01/2026), để câu trả lời không dùng quy định cũ.

## 5. Đánh giá

Golden set: 50 câu ([evals/golden_set.json](../evals/golden_set.json)); 45 câu có đáp án ở cấp Điều.

| Chiến lược | hit@1 | hit@3 | hit@5 | MRR@10 |
|---|---|---|---|---|
| Dense | 0,47 | 0,69 | 0,69 | 0,56 |
| Hybrid (+BM25) | 0,60 | 0,67 | 0,80 | 0,68 |
| + Phân tích truy vấn pháp luật | 0,89 | 0,93 | 0,98 | 0,92 |
| + Cohere rerank | **0,96** | **1,00** | **1,00** | **0,98** |

Riêng nhóm câu hỏi ngữ nghĩa: hit@1 đi từ 0,70 (dense) lên 0,83 (hybrid) và 0,93 (đầy đủ).
Chi tiết: [evals/retrieval_report.md](../evals/retrieval_report.md).

**Cách đọc số liệu:**

- Câu hỏi ngữ nghĩa do DeepSeek sinh từ chính corpus, chưa được người kiểm duyệt.
- Câu trích dẫn và sửa đổi được tạo theo mẫu có sẵn số điều, số hiệu; điểm 1,00 chỉ chứng tỏ bộ lọc theo trích dẫn hoạt động.
- Bảng trên chỉ đo **retrieval**; chất lượng câu trả lời xem mục 5.1.

### 5.1. Đánh giá câu trả lời (end-to-end)

Chạy cả 50 câu qua đúng luồng chat; `deepseek-flash` vừa trả lời vừa chấm, chưa được người kiểm duyệt.

| Nhóm | Số câu | Truy xuất đúng điều | Trích dẫn đúng | Nêu đúng văn bản sửa đổi | Correctness | Faithfulness |
|---|---|---|---|---|---|---|
| Tất cả | 50 | 1,00 | 0,98 | 1,00 | 0,98 | 0,98 |
| Ngữ nghĩa | 30 | 1,00 | 0,97 | – | 1,00 | 1,00 |
| Trích dẫn | 8 | 1,00 | 1,00 | – | 1,00 | 1,00 |
| Sửa đổi | 7 | 1,00 | 1,00 | 1,00 | 0,86 | 0,86 |
| Ngoài phạm vi | 5 | – | – | – | 1,00 | 1,00 |

Trung bình khoảng 5 giây/câu. Chi tiết: [evals/answer_report.md](../evals/answer_report.md).

- Câu `amendment-40` bị chấm 0 do đáp án tham chiếu ghi sai: Luật 123/2025/QH15 **bãi bỏ** Điều 73
  (đã đối chiếu văn bản), câu trả lời của hệ thống đúng. Đáp án trong golden set đã được sửa; bảng giữ
  nguyên số liệu của lần chạy.
- `semantic-10` đúng nội dung nhưng trích Luật sửa đổi thay vì điều được kỳ vọng.
- Lần chạy này thực hiện trước khi sửa lỗi parser mất tiêu đề điều và nạp lại dữ liệu.

### 5.2. Tự kiểm tra khi chat

Mỗi câu trả lời có truy xuất được một lượt gọi LLM chạy nền chấm faithfulness (0 / 0,5 / 1) và ghi vào trace
Langfuse. Bước này chỉ để theo dõi: không sửa hay chặn câu trả lời, dùng cùng mô hình, chưa được đối chiếu với
người chấm.

## 6. Hạn chế

- Corpus nhỏ (17 văn bản); văn bản quá dài hoặc vượt ngân sách chunk không được nạp.
- Tình trạng hiệu lực lấy theo bộ dữ liệu nguồn, cần đối chiếu với vbpl.vn trước khi dùng thật.
- Quan hệ sửa đổi cấp Điều chỉ có khi cả hai văn bản đã được nạp và câu lệnh sửa đổi theo mẫu thông dụng.
- Chưa chạy đánh giá RAGAS đầy đủ; mã thí nghiệm RAGAS vẫn dùng bộ truy xuất GraphRAG cũ.
- Giới hạn tốc độ mặc định toàn ứng dụng không áp dụng cho các router con (3 test `xfail`).
- Xoá dataset trong trang quản trị trả về 501 vì API của Langfuse không cho phép.
- Khoá Cohere dùng thử bị giới hạn lượt gọi; khi lỗi, hệ thống giữ thứ tự hybrid.
- Mật khẩu mặc định đơn giản: chỉ dùng để demo trên máy cá nhân.

## 7. Hướng phát triển

- Nạp toàn bộ văn bản giáo dục và cập nhật định kỳ.
- Lưu phiên bản hợp nhất của từng Điều theo thời điểm.
- Người am hiểu pháp luật duyệt golden set và kiểm tra điểm chấm câu trả lời.
