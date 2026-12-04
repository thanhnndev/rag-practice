# MVP Canvas

> [!NOTE]
> Unified view combining user-centric goals (Vietnamese) and agent-optimized implementation priorities (English).

## 1. MVP Strategy (English)

### Critical Jobs-To-Be-Done
1. Query operational regulations (exam rules, graduation, etc.).
2. Diff analysis between old and new regulations.
3. Compliance verification against latest legal memos.

### Feature Implementation Priority
| Feature ID | Feature Name | Agent Implementation Priority |
| :--- | :--- | :--- |
| **F01** | RAG-based Chatbot | **Highest** (Citations required) |
| **F02** | Regulation Diff Tool | **High** (Comparison logic) |
| **F03** | Smart Alert System | **Medium** (Metadata tracking) |
| **F04** | Web Portal (FastAPI/NextJS) | **High** (UI/Auth) |

---

## 2. Chi tiết Canvas (Tiếng Việt)

| STT | Thành phần | Nội dung chi tiết |
| :--- | :--- | :--- |
| [1] | **Target User** | • Giảng viên các khoa/bộ môn.<br>• Cán bộ phòng Đào tạo, Công tác sinh viên, Tổ chức cán bộ.<br>• Ban giám hiệu và người phụ trách tuân thủ nội bộ. |
| [2] | **Job-to-be-done** | • Tra cứu nhanh điều khoản áp dụng trong bối cảnh nghiệp vụ cụ thể.<br>• Hiểu sự khác nhau giữa văn bản cũ và văn bản mới khi có cập nhật.<br>• Giảm rủi ro sai phạm nhờ câu trả lời có trích dẫn nguồn rõ ràng. |
| [3] | **Pain point** | • Quá tải thông tin: nhiều văn bản chồng chéo, khó lần theo cấu trúc Chương > Mục > Điều > Khoản.<br>• Rào cản ngôn ngữ: thuật ngữ pháp lý khó đọc, khó hiểu, dễ suy diễn sai.<br>• Trễ thông tin: không biết văn bản nào còn hiệu lực, văn bản nào thay thế hoặc bổ sung. |
| [6] | **Core outcome** | • **Tốc độ**: trả lời đúng trọng tâm trong vài giây.<br>• **Độ tin cậy**: mọi câu trả lời pháp lý phải kèm citation rõ ràng.<br>• **Khả năng kiểm soát**: có session, audit log, và quản trị user/API key. |
| [7] | **MVP features** | **What to build:** Chat RAG (FastAPI/SSE), Hybrid retrieval (Qdrant + Jina Rerank), JWT/API Key Auth, Admin Dashboard.<br>**What NOT to build:** CLI-only prototype, legal advice outside the domain. |
| [8] | **Validation metric** | • **Accuracy**: > 90%.<br>• **Citation Coverage**: 100%.<br>• **Latency**: < 5s. |

---
*Cập nhật lần cuối: 30/04/2026*
