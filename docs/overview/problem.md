# Project Problem Statement

> [!NOTE]
> This document combines technical specifications for AI agents and qualitative context for human readers.

## 1. Technical Context & Scale (English)
- **Dataset**: 1,000+ legal documents including 200+ circulars (thông tư), decrees (nghị định), and thousands of university-specific regulations.
- **Language**: Complex legal and educational terminology.
- **Problem**: Users (faculty/staff) take 30-60 mins to find a single regulation. 40% are unaware of updates, leading to systemic non-compliance risks.
- **Core Objectives**:
  - **Speed**: Accurate answers in < 5 seconds.
  - **Traceability**: 100% of answers MUST include citations (Article, Clause, Document ID).
  - **Technical Constraints**: OpenAI/Anthropic LLM, Qdrant Vector DB, FastAPI Backend, PostgreSQL.

---

## 2. Mô tả bài toán chi tiết (Tiếng Việt)

### Bối cảnh
- Dự án đang giải quyết bài toán tra cứu và hiểu quy định pháp luật Việt Nam, ưu tiên ngữ cảnh giáo dục: thông tư, nghị định, quyết định, quy chế nội bộ, và các văn bản cập nhật liên quan đến giảng viên, cán bộ quản lý, và phòng ban chuyên môn.
- Người dùng hiện phải đọc tài liệu dài, ngôn ngữ pháp lý khó hiểu, và thường mất nhiều thời gian để xác định điều khoản áp dụng, văn bản còn hiệu lực, hoặc điểm thay đổi giữa bản cũ và bản mới.
- Khi hệ thống văn bản thay đổi liên tục, rủi ro lớn nhất là trả lời sai hoặc bỏ sót nguồn trích dẫn. Vì vậy sản phẩm phải ưu tiên độ chính xác, khả năng truy vết, và câu trả lời có dẫn chiếu rõ ràng.

### Yêu cầu sản phẩm
- Hệ thống phải là web application hoàn chỉnh, có thể triển khai online.
- Bắt buộc có đăng nhập, phân quyền cơ bản, lịch sử hội thoại, và trích dẫn nguồn cho mọi câu trả lời pháp lý.
- Cần có lớp quản trị để quản lý user, API key, và audit log.
- Không chấp nhận mô hình demo notebook, script CLI độc lập, hoặc prototype chỉ chạy cục bộ.

### Tiêu chí thành công
- Người dùng đặt câu hỏi bằng ngôn ngữ thường và nhận được câu trả lời ngắn gọn, đúng trọng tâm, có citation rõ.
- Hệ thống giảm đáng kể thời gian tra cứu so với cách tìm thủ công.
- Khi có văn bản mới hoặc thay đổi nội dung, hệ thống vẫn giữ được khả năng truy vết và so sánh.

---
*Cập nhật lần cuối: 30/04/2026*
