# Kế hoạch tích hợp LangSmith Observability cho Hệ thống GraphRAG

Tài liệu này phác thảo kế hoạch tích hợp chi tiết nhằm xây dựng khả năng giám sát (Observability), đo lường hiệu năng và đánh giá chất lượng (Evaluation) toàn diện cho luồng **RAG Pipeline** và **ReAct Agent** của dự án.

---

## 🎯 Mục tiêu dự án (Objectives)
1. **Giám sát thời gian thực (Real-time Tracing):** Ghi nhận 100% các lượt tương tác của người dùng, tự động phân rã luồng xử lý thành dạng cây (Tree Traces) để cô lập độ trễ (latency bottleneck).
2. **Đo lường độ chi tiết cao (High-Fidelity Tracking):** Ghi nhận chi tiết từng bước: chuẩn hóa query, tìm kiếm Vector (Qdrant), duyệt đồ thị (Neo4j), Reranking (Cross-Encoder), và LLM Prompt Processing.
3. **Theo dõi TTFT & Chi phí:** Đo lường chính xác thời gian sinh ký tự đầu tiên (TTFT) trong chế độ Streaming và thống kê chi phí Token theo ngày.
4. **Hệ thống đánh giá liên tục (Continuous Evaluation):** Tích hợp bộ **50 Golden Cases** hiện có làm LangSmith Dataset để chạy đánh giá tự động (Faithfulness, Relevance, Citation) sau mỗi lần cập nhật mã nguồn.

---

## 🗺️ Kế hoạch triển khai (4-Phase Roadmap)

```mermaid
gantt
    title Kế hoạch Tích hợp LangSmith Observability
    dateFormat  YYYY-MM-DD
    section Phase 1: Setup & Core Config
    Cấu hình Env & Khởi tạo Client          :active, p1_1, 2026-05-09, 1d
    Xây dựng Observability Module          :active, p1_2, 2026-05-09, 1d
    section Phase 2: Pipeline Instrumentation
    Trace luồng Retrieval Engine (Qdrant/Neo4j) :after p1_2, p2_1, 2d
    Trace luồng ReAct Agent & Tools         :after p2_1, p2_2, 1d
    Gia cố Streaming TTFT                  :after p2_2, p2_3, 1d
    section Phase 3: Eval & Benchmark Integration
    Upload 50 Golden Cases Dataset          :p3_1, 2026-05-13, 1d
    Tích hợp bộ Custom Evaluators          :p3_2, after p3_1, 2d
    section Phase 4: Verification & Dashboard
    Stress test kiểm tra độ trễ (overhead)  :p4_1, 2026-05-16, 1d
    Xây dựng Dashboard & Tổng kết          :p4_2, after p4_1, 1d
```

---

### 🟢 Phase 1: Thiết lập môi trường & Khởi tạo (Setup & Core Config)
*Mục tiêu: Đảm bảo thư viện được tích hợp không gây lỗi crash runtime khi không có API Key hoặc tắt kết nối.*

- [ ] **Bước 1.1: Cấu hình dependencies & `.env`**
  - Thêm `langsmith` vào file quản lý dependencies (nếu chưa có).
  - Cập nhật [.env.example](file:///home/kuokdavinci/A20-App-036/.env.example) các biến môi trường:
    ```env
    LANGCHAIN_TRACING_V2=true
    LANGCHAIN_ENDPOINT="https://api.smith.langchain.com"
    LANGCHAIN_API_KEY="your_langsmith_api_key_here"
    LANGCHAIN_PROJECT="vbpl-graphrag-prod"
    ```
- [ ] **Bước 1.2: Xây dựng module quản lý tập trung `src/core/observability.py`**
  - Khởi tạo Client LangSmith với cơ chế **Fallback an toàn** (nếu thiếu API Key hoặc lỗi mạng, hệ thống tự động chạy bypass để không gây sập API chính).
  - Cung cấp các decorator hoặc wrapper chuẩn hóa để dễ dàng bọc các hàm bất đồng bộ (async).

---

### 🟡 Phase 2: Đo lường chi tiết luồng dữ liệu (Pipeline Instrumentation)
*Mục tiêu: Áp dụng cơ chế tracing lồng nhau để phân tách trực quan từng bước của RAG trên Dashboard.*

- [ ] **Bước 2.1: Tracing tầng Retrieval Engine (`src/retrieval/engine.py`)**
  - Bọc hàm gọi chính của `RetrievalEngine` bằng `@traceable(name="GraphRAG_Hybrid_Retrieval")`.
  - Gắn thẻ con (Child Spans) cho các bước nhỏ hơn bên trong:
    - `Query_Preprocessing` (Regex normalize, dictionary expansion).
    - `Vector_Search_Qdrant` (Đẩy kèm tham số `alpha`, `top_k`).
    - `Graph_Traversal_Neo4j` (Ghi nhận câu lệnh Cypher đã thực thi và số lượng node duyệt).
    - `Reciprocal_Rank_Fusion_RRF`.
    - `CrossEncoder_Rerank` (Ghi lại điểm số trước và sau khi rerank).
- [ ] **Bước 2.2: Tracing tầng Agent & Tools (`src/agent/`)**
  - Trace luồng ReAct Loop chính trong `agent.py` để quan sát logic "suy nghĩ" (Thought -> Action -> Observation) của mô hình.
  - Trace tool `search_legal_knowledge` trong `tools.py` để thấy mối liên kết truyền dữ liệu giữa Agent và bộ máy tìm kiếm.
- [ ] **Bước 2.3: Tối ưu hóa đo lường TTFT cho Streaming**
  - Cập nhật module `streaming.py` để ghi nhận chính xác mốc thời gian chunk token đầu tiên được bắn về Client, giúp đo lường chỉ số UX trực tiếp trên LangSmith.

---

### 🔵 Phase 3: Đồng bộ Đánh giá tự động (Eval & Benchmark Integration)
*Mục tiêu: Đưa bộ 50 câu test cases pháp lý giáo dục lên LangSmith làm hạ tầng kiểm thử regression test.*

- [ ] **Bước 3.1: Đồng bộ hóa Golden Dataset lên đám mây**
  - Viết một script tự động `scripts/upload_eval_dataset.py` đọc từ tệp cục bộ `data/eval/test_cases.json` và đồng bộ lên LangSmith Dataset dưới tên `vbpl_educational_golden_set`.
- [ ] **Bước 3.2: Tích hợp Bộ đánh giá tự động (Custom Evaluators)**
  - Áp dụng các bộ Judge (Faithfulness, Relevance, Citation) viết bằng Prompt của OpenAI/Gemini làm các custom evaluators trong LangSmith.
  - Tích hợp để khi chạy kiểm thử từ terminal, kết quả điểm số tự động lưu và vẽ biểu đồ so sánh trực tiếp trên giao diện web của LangSmith.

---

### 🟣 Phase 4: Kiểm nghiệm, Đo đạc độ trễ & Dashboard hoàn chỉnh
*Mục tiêu: Bàn giao hệ thống sạch, mượt mà và không sinh overhead.*

- [ ] **Bước 4.1: Đo đạc Overhead & Tối ưu hóa**
  - Chạy thử nghiệm 100 câu hỏi song song để đo xem việc gửi Log lên LangSmith có làm tăng độ trễ (latency overhead) của API chính hay không. Đảm bảo chạy 100% bất đồng bộ (non-blocking).
- [ ] **Bước 4.2: Thiết lập Dashboard trên LangSmith**
  - Cấu hình biểu đồ theo dõi các chỉ số KPI: **Tỉ lệ lỗi (Error Rate)**, **Thời gian phản hồi 95th-percentile Latency**, **Chi phí Token theo ngày**.
  - Đóng gói mã nguồn và lập tài liệu bàn giao kỹ thuật hướng dẫn cho Team sử dụng.

---

## 📈 Kết quả đầu ra kỳ vọng (Deliverables)
1. **Trace trực quan 100% luồng:**
   ```
   [ReAct_Agent_Loop] 
   └── [search_legal_knowledge]
       └── [GraphRAG_Hybrid_Retrieval]
           ├── [Query_Preprocessing]
           ├── [Vector_Search_Qdrant]
           ├── [Graph_Traversal_Neo4j]
           ├── [RRF_Fusion]
           └── [CrossEncoder_Rerank]
   ```
2. **Dashboard quản lý KPI:** Theo dõi chi tiết lượng tiền chi tiêu và tốc độ xử lý hàng giờ.
3. **Môi trường Benchmark chuẩn:** Cho phép chạy so sánh so với các phiên bản code cũ (A/B testing) chỉ bằng 1 câu lệnh.
