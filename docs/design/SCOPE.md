# Scope: Design Brief cho Team Designer — Redesign AI Chatbot Frontend

## 1. Framing the Question

**Câu hỏi chính:** Làm thế nào để tạo ra một tài liệu thiết kế đầy đủ, chi tiết, giúp team designer hiểu rõ toàn bộ flow, chức năng, và trải nghiệm người dùng hiện tại của website AI Chatbot Agents — từ đó redesign lại giao diện frontend?

**Mục tiêu của tài liệu:**
- Team designer có thể đọc 1 tài liệu duy nhất và hiểu được **toàn bộ sản phẩm**
- Nắm được **user flow** từ lúc vào trang → đăng nhập → chat → quản lý session
- Hiểu rõ **admin flow** — admin có thể làm gì, ở đâu, flow ra sao
- Biết được **tất cả các chức năng** hiện có (frontend + admin)
- Thấy được **hiện trạng UI** (công nghệ, component, layout) để biết điểm mạnh / điểm cần cải thiện
- Có đủ thông tin để **thiết kế wireframe/mockup** mà không cần hỏi developer thêm

## 2. Success Criteria

Một tài liệu thiết kế hữu ích cần bao gồm:

| Criteria | Mô tả |
|---|---|
| **Tổng quan dự án** | Mục đích, đối tượng người dùng, công nghệ sử dụng |
| **Sơ đồ luồng người dùng (User Flow)** | Diagram từ landing → login → chat → admin |
| **Inventory các trang** | Danh sách tất cả pages, URL, mô tả chức năng |
| **Chức năng User** | Chi tiết những gì User có thể làm |
| **Chức năng Admin** | Chi tiết những gì Admin có thể làm (7 trang admin) |
| **Chat Flow chi tiết** | SSE streaming, thinking steps, source citations, feedback, edit message, regenerate |
| **Session Management** | Tạo, chọn, xóa conversation |
| **Authentication Flow** | Login, logout, role-based access, session cookie |
| **Thành phần UI hiện tại** | Components, design system (Tailwind, shadcn/ui), dark mode |
| **Gợi ý cải thiện UX** | Điểm yếu hiện tại và đề xuất hướng redesign |
| **Responsive** | Trạng thái responsive hiện tại |

## 3. Research Angles

### Angle 1: Phân tích Frontend Codebase (Next.js)
- Quét toàn bộ `web/app/` để inventory các trang và routes
- Phân tích `web/components/` để hiểu UI component hiện có
- Phân tích `web/lib/` để hiểu API hooks và data flow
- Review `static/index.html` — legacy frontend (vanilla JS, có giao diện pro-design hơn)
- Đánh giá design system: Tailwind CSS, shadcn/ui, dark mode support

### Angle 2: Phân tích User Flow & Admin Flow
- Vẽ sơ đồ luồng người dùng (User Journey)
- Vẽ sơ đồ luồng admin (Admin Journey)
- Chi tiết hóa Chat flow: SSE streaming, error handling, thinking steps
- Chi tiết hóa Session management flow
- Chi tiết hóa Authentication & role-based access flow

### Angle 3: Đánh giá UX hiện tại & Gợi ý Redesign
- Điểm mạnh: SSE streaming, thinking steps visualization, source cards, feedback buttons
- Điểm yếu: UI cơ bản, thiếu branding, emoji icons, không có onboarding, responsive còn hạn chế
- So sánh với các AI chatbot UI phổ biến (ChatGPT, Claude, Gemini)
- Đề xuất các cải thiện UX/UI cụ thể

## 4. Output

- **Phase 2:** 3 research docs trong `research/`:
  - `research/01-frontend-analysis.md` — Phân tích codebase
  - `research/02-user-flows.md` — User & Admin flows
  - `research/03-ux-assessment.md` — UX assessment & redesign suggestions
- **Phase 3:** `RECOMMENDATION.md` — Tài liệu thiết kế hoàn chỉnh gửi team designer
