# 🗺️ Lộ trình Phát triển Legal RAG Dashboard (Updated)

Dự án tập trung vào việc tối ưu hóa khả năng truy xuất (Retrieval) và phản hồi (Response) cho dữ liệu văn bản pháp luật Việt Nam thông qua kiến trúc Agentic GraphRAG.

## 📌 Nguyên tắc cốt lõi
- **Groundedness First**: Mọi phản hồi phải dựa trên trích dẫn thực tế.
- **Cascading Logic**: Phễu lọc dữ liệu (FAQ -> Router -> Agent) để tối ưu chi phí và tốc độ.
- **Agentic Autonomy**: Agent có quyền tự quyết định việc tra cứu, sửa lỗi và phản biện dữ liệu.

---

### 🚀 Roadmap: Micro-Milestone Breakdown

#### 🔵 Milestone 1: Deep Retrieval Evaluation (Hoàn thành ✅)
- [x] **Retrieval Metrics Suite**: Hit Rate @ K và MRR.
- [x] **Golden Dataset Update**: 37 Test Cases chuẩn.
- [x] **Automated Eval Report**: Thực hiện thí nghiệm Exp 00 - Exp 07.

#### 🔵 Milestone 2: Intelligent Metadata Filtering (Hoàn thành ✅)
- [x] **Rule-based Extractor**: Triển khai QueryFilterExtractor (Year, Scope, DocType).
- [x] **Performance Chốt**: Đạt **81.1% Hit Rate**.

#### 🔵 Milestone 3: Semantic Router & Intent Detection (Hoàn thành ✅)
- [x] **Intent Classifier**: Phân loại (Legal, Chitchat, Ambiguous, OOS).
- [x] **General Knowledge DB**: FAQ Store tích hợp Qdrant.

#### 🔵 Milestone 4: UI/UX Pro Max & Streaming (Hoàn thành ✅)
- [x] **Streaming Response**: Luồng SSE token-by-token.
- [x] **Source Citation UI**: Hiển thị trích dẫn dạng Card trực quan.

#### 🟠 Milestone 5: Advanced Agentic Architecture (TRỌNG TÂM TIẾP THEO 🏗️)
Mục tiêu: Hoàn thiện bộ não điều phối và tối ưu hóa chất lượng tra cứu sâu.

- [ ] **Phase 5.1: Cascading Pipeline Integration**
  - Kết nối FAQ -> Semantic Router -> Agent thành một luồng duy nhất trong `chat_router.py`.
  - Đảm bảo "Early Exit" khi khớp FAQ để tiết kiệm chi phí LLM.
- [ ] **Phase 5.2: Intelligent Tool Augmentation (NER & Rewrite)**
  - Tích hợp `QueryRewriter` vào bên trong `search_legal_knowledge` tool.
  - Tự động thực hiện Multi-query (tạo 2-3 biến thể) và gộp kết quả (Fusion) trước khi trả về cho Agent.
  - Sử dụng `QueryFilterExtractor` để tạo Hard Filters (Metadata) tự động cho mỗi lần gọi Tool.
- [ ] **Phase 5.3: Agent Reasoning & Reflection (Self-Correction)**
  - Cấu trúc lại System Prompt để Agent thực hiện bước "Lập kế hoạch" (Planning) trước khi search.
  - Triển khai bước "Kiểm chứng" (Reflection): Agent tự đánh giá kết quả tra cứu, nếu thiếu thông tin sẽ tự động search lại với từ khóa khác.
- [ ] **Phase 5.4: Temporal & Relationship Reasoning**
  - Agent nhận diện mốc thời gian để chủ động gọi `TemporalRetriever`.
  - Agent phân tích các quan hệ `AMENDS` (Sửa đổi) và `SUPERSEDES` (Thay thế) từ Graph để cảnh báo người dùng về hiệu lực văn bản.

#### 🔵 Milestone 6: Production Hardening & Security
- [ ] **Guardrails**: Kiểm soát đầu ra để tránh AI đưa ra lời khuyên pháp lý sai lệch hoặc nguy hiểm.
- [ ] **Performance Audit**: Tối ưu hóa độ trễ (Latency) của toàn bộ luồng Cascading.

---

## 📈 Lịch sử Thí nghiệm (Summary)
- **Baseline**: 59.5% Hit Rate.
- **Weighted Alpha 0.7**: 74.0% Recall@10.
- **Metadata Hybrid (Current)**: **81.1% Hit Rate** (Stable).

---

## 🛠️ Tech Stack của Agent Framework
- **Orchestration**: Custom Multi-turn ReAct Loop (FastAPI + AsyncOpenAI).
- **Brain**: GPT-4o-mini / Qwen-2.5-72B-Instruct.
- **Memory**: SQL-based Session History (PostgreSQL).
- **Tools**: GraphRAG Search, Temporal Retriever, FAQ Lookup.
