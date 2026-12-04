# GraphRAG Evaluation Framework

Cấu trúc thư mục đánh giá (evaluation) của dự án GraphRAG.

## Cấu trúc thư mục
- `cases/`: Chứa các bộ dữ liệu kiểm thử (JSON).
- `metrics/`: Chứa logic tính toán các chỉ số (Hit@K, MRR, Latency) và các Class cơ sở.
- `scripts/`: Chứa các script thực thi việc đánh giá và so sánh.
- `results/`: Nơi lưu trữ các kết quả đánh giá (JSON reports).

## Cách chạy đánh giá

### 1. Đánh giá hiệu năng GraphRAG
```bash
uv run python eval/scripts/evaluate_graphrag.py
```

### 2. So sánh Legacy vs GraphRAG
```bash
uv run python eval/scripts/compare_systems.py
```

### 3. Chạy các bài test tùy chỉnh
```bash
uv run python eval/scripts/custom_test.py
```

## Cách thêm bài test mới
Để thêm một bài test mới, bạn có thể tạo một class kế thừa từ `BaseEvalTask` trong `eval/metrics/base.py` và đăng ký nó vào `TestSuite`. Xem ví dụ tại `eval/scripts/custom_test.py`.

## Bộ testcase GraphRAG luật giáo dục

File `cases/education_graphrag_coverage_50.json` chứa 50 testcase chuẩn để kiểm thử coverage của hệ thống GraphRAG luật giáo dục. Bộ này tập trung vào các nhóm:

- Tra cứu trực tiếp theo điều/khoản/văn bản.
- So sánh nhiều điều hoặc nhiều chính sách gần nghĩa.
- Lọc metadata theo `document_number`, `doc_type`, `authority`, `province`, `school_year`, `education_level`, `status`.
- Case dữ liệu địa phương đã ingest như Bà Rịa - Vũng Tàu, Đắk Lắk, Cần Giờ.
- Case nhiễu gồm viết tắt, lỗi chính tả, thiếu dấu, câu hỏi mơ hồ.
- Case chống hallucination khi không có căn cứ hoặc văn bản không tồn tại.

Mỗi testcase có `retrieval_targets` để dùng được với cả Postgres và Qdrant khi metadata đã được inject chung với chunk.
