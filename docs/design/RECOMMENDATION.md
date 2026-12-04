# 📐 Tài Liệu Thiết Kế — Redesign AI Chatbot Frontend

> **Gửi:** Team Designer
> **Dự án:** Legal AI — Vietnam Educational Law Intelligence
> **Ngày:** 06/05/2026
> **Mục đích:** Cung cấp đầy đủ thông tin về website hiện tại để team designer redesign lại giao diện frontend

---

## Mục Lục

1. [Tổng quan dự án](#1-tổng-quan-dự-án)
2. [Đối tượng người dùng](#2-đối-tượng-người-dùng)
3. [Công nghệ sử dụng](#3-công-nghệ-sử-dụng)
4. [Sơ đồ luồng tổng thể](#4-sơ-đồ-luồng-tổng-thể)
5. [Inventory các trang](#5-inventory-các-trang)
6. [User Flow — Chi tiết](#6-user-flow--chi-tiết)
7. [Admin Flow — Chi tiết](#7-admin-flow--chi-tiết)
8. [Bảng chức năng đầy đủ](#8-bảng-chức-năng-đầy-đủ)
9. [Chat Flow — Chi tiết kỹ thuật](#9-chat-flow--chi-tiết-kỹ-thuật)
10. [Thành phần UI hiện tại](#10-thành-phần-ui-hiện-tại)
11. [Đánh giá UX hiện tại](#11-đánh-giá-ux-hiện-tại)
12. [Đề xuất cải thiện](#12-đề-xuất-cải-thiện)
13. [Wireframe Concept](#13-wireframe-concept)
14. [Yêu cầu thiết kế](#14-yêu-cầu-thiết-kế)
15. [Deliverables mong đợi](#15-deliverables-mong-đợi)

---

## 1. Tổng quan dự án

### 1.1. Sản phẩm là gì?

**Legal AI** là một web application sử dụng AI (LLM + GraphRAG) để giúp người dùng trong lĩnh vực giáo dục tra cứu nhanh các quy định pháp luật Việt Nam — bao gồm thông tư, nghị định, quyết định, quy chế nội bộ của trường đại học.

### 1.2. Vấn đề giải quyết

- Người dùng (giảng viên, cán bộ) hiện phải **mất 30-60 phút** để tìm một quy định
- **40% không biết** về các cập nhật văn bản mới
- Văn bản pháp lý dài, ngôn ngữ khó hiểu, nhiều văn bản chồng chéo

### 1.3. Giải pháp

- **Chatbot AI** — Hỏi bằng ngôn ngữ thường, nhận câu trả lời ngắn gọn kèm trích dẫn nguồn
- **GraphRAG** — Kết hợp Vector Search + Graph Database để tìm kiếm chính xác
- **Admin Dashboard** — Quản lý users, API keys, theo dõi hệ thống

### 1.4. Tiêu chí thành công

| Tiêu chí | Mục tiêu |
|---|---|
| Tốc độ trả lời | < 5 giây |
| Trích dẫn nguồn | 100% câu trả lời pháp lý phải có citation |
| Độ chính xác | > 90% |

---

## 2. Đối tượng người dùng

### 2.1. User (Người dùng thường)

| Nhóm | Mô tả |
|---|---|
| Giảng viên | Cần tra cứu quy chế, quy định liên quan đến giảng dạy, nghiên cứu |
| Cán bộ quản lý | Cần tra cứu văn bản hành chính, nhân sự, tài chính |
| Nhân viên phòng ban | Cần tra cứu quy trình, thủ tục nội bộ |

### 2.2. Admin (Quản trị viên)

| Nhóm | Mô tả |
|---|---|
| System Admin | Quản lý users, API keys, theo dõi hiệu năng hệ thống |
| Data Admin | Quản lý pipeline dữ liệu (Qdrant vector store) |

---

## 3. Công nghệ sử dụng

### 3.1. Frontend (cần redesign)

| Thành phần | Công nghệ |
|---|---|
| Framework | **Next.js 16** (App Router) |
| UI Library | **React 19** |
| Styling | **Tailwind CSS 4** |
| Component primitives | shadcn/ui + base-ui/react |
| Icons | lucide-react |
| Markdown | react-markdown |
| Language | TypeScript |

### 3.2. Backend (không cần redesign)

| Thành phần | Công nghệ |
|---|---|
| API Server | FastAPI (Python) |
| Database | PostgreSQL |
| Vector DB | Qdrant |
| Graph DB | Neo4j |
| Cache | Redis |
| LLM | OpenAI / Anthropic |

### 3.3. Deployment

| Thành phần | Công nghệ |
|---|---|
| Container | Docker + Docker Compose |
| Hosting | VPS / Cloud |

---

## 4. Sơ đồ luồng tổng thể

```
┌──────────────┐
│  Mở website  │
│     (/)      │
└──────┬───────┘
       │
       ▼
┌──────────────────┐
│ Có session cookie?│
└────┬────────┬────┘
     │ Không   │ Có
     ▼         ▼
┌─────────┐  ┌──────────────┐
│ /login  │  │ Check role   │
│         │  └──┬────────┬──┘
│ Email   │     │        │
│ Password│     ▼        ▼
│ Submit  │   Admin     User
└────┬────┘   /admin    /chat
     │
     ▼
┌─────────────┐
│ Login thành │
│ công?       │
└──┬──────┬───┘
   │ OK   │Fail
   ▼      ▼
 /admin  Báo lỗi
 /chat   (tiếng Việt)
```

---

## 5. Inventory các trang

### 5.1. Public Pages (không cần đăng nhập)

| # | Route | Tên | Mô tả |
|---|---|---|---|
| 1 | `/` | Root | Tự động redirect — chưa có nội dung |
| 2 | `/login` | Login | Form đăng nhập (email + password) |

### 5.2. User Pages (cần đăng nhập)

| # | Route | Tên | Mô tả |
|---|---|---|---|
| 3 | `/chat` | Chat | Trang chat chính — core product |

### 5.3. Admin Pages (cần role=admin)

| # | Route | Tên | Mô tả |
|---|---|---|---|
| 4 | `/admin` | Admin Dashboard | Tổng quan: metrics, quick links, recent audit |
| 5 | `/admin/users` | Users Management | CRUD users, activate/deactivate |
| 6 | `/admin/keys` | API Keys Management | Tạo, revoke API keys |
| 7 | `/admin/audit` | Audit Logs | Lịch sử requests với bộ lọc |
| 8 | `/admin/metrics` | System Metrics | Thống kê hệ thống |
| 9 | `/admin/tracing` | Request Tracing | Timeline requests |
| 10 | `/admin/pipeline` | Data Pipeline | Trạng thái Qdrant vector store |

---

## 6. User Flow — Chi tiết

### 6.1. Đăng nhập → Chat

```
1. User mở website → Redirect đến /login
2. Nhập email + password → Nhấn "Sign in"
3. Hệ thống xác thực → Tạo session cookie (HttpOnly)
4. Lấy thông tin user (role) từ /api/auth/me
5. Redirect:
   - Admin → /admin
   - User → /chat
```

### 6.2. Sử dụng Chat

```
1. User vào /chat → Thấy:
   - Sidebar bên trái: danh sách conversations + nút "+ New"
   - Khu vực chính: welcome message "Start a conversation"
   - Input field ở dưới cùng

2. Tạo conversation mới:
   - Nhấn "+ New" → Nhập tên conversation
   - Conversation mới tạo → Auto-select

3. Gửi tin nhắn:
   - Nhập câu hỏi → Nhấn Enter hoặc nút "Send"
   - User message hiện ngay (góc phải, nền xanh)
   - Hệ thống streaming response (token-by-token)
   - Trong khi streaming:
     • Hiển thị "Assistant is typing..."
     • Hiển thị "Agent Thinking" — danh sách tool calls
     • Tool đang chạy: 💙 spinner
     • Tool xong: ✅ checkmark + gạch ngang
   - Response hoàn tất:
     • Hiển thị "Nguồn tham khảo" (source cards)
     • Hiển thị nút 👍 👎 (feedback)
     • Input mở lại, nút "Send" + "Regenerate"

4. Quản lý conversations:
   - Click conversation trong sidebar → Load messages
   - Hover conversation → Hiện nút xóa (×)
   - Xác nhận xóa → Xóa conversation

5. Chỉnh sửa tin nhắn:
   - Hover vào tin nhắn của mình → Hiện nút ✏️
   - Click edit → Sửa nội dung
   - Enter → Gửi lại, xóa các response sau đó

6. Feedback:
   - Nhấn 👍 hoặc 👎 → Gửi feedback
   - Hiện textarea tùy chọn → Nhập góp ý → Gửi
```

### 6.3. Xử lý lỗi

```
Khi có lỗi, hiển thị message tiếng Việt:
• 💬 "Vui lòng chọn hoặc tạo một cuộc trò chuyện trước"
• 🌐 "Mất kết nối đến máy chủ"
• 🔧 "Không thể kết nối đến máy chủ backend"
• ⏱️ "Phản hồi mất nhiều thời gian hơn dự kiến"
• 🔍 "Tôi không tìm thấy thông tin cụ thể"
• ⚠️ "Đã xảy ra lỗi. Vui lòng thử lại"
```

---

## 7. Admin Flow — Chi tiết

### 7.1. Admin Dashboard (`/admin`)

```
Khi admin login → Vào /admin
├── Hiển thị 4 metric cards:
│   • 👤 Users (tổng số)
│   • 🔑 Active Keys
│   • 💬 Sessions
│   • 📨 Messages
├── Hiển thị Qdrant status badge (Up/Down)
├── 6 Quick link cards:
│   • Users → /admin/users
│   • API Keys → /admin/keys
│   • Audit Logs → /admin/audit
│   • Metrics → /admin/metrics
│   • Tracing → /admin/tracing
│   • Pipeline → /admin/pipeline
└── Recent Requests table (5 entries gần nhất)
    • Method, Path, Status, Duration, Time
    • Link "View all →" đến /admin/audit
```

### 7.2. Users Management (`/admin/users`)

```
Chức năng:
├── Xem danh sách users (20 users/page)
│   • Email, Role badge, Status badge, Created At
├── Tạo user mới (modal)
│   • Email, Password (≥8 ký tự), Role (user/admin), Active checkbox
├── Edit user (modal)
│   • Change role, toggle active
│   • Không thể deactivate chính mình
├── Activate/Deactivate user
│   • Confirm dialog trước khi thực hiện
└── Pagination (Previous/Next)
```

### 7.3. API Keys Management (`/admin/keys`)

```
Chức năng:
├── Xem danh sách API keys (20 keys/page)
│   • Key ID (8 ký tự đầu), User Email, Name, Status, Created At
├── Tạo API key mới (modal)
│   • Select user (dropdown), optional name
│   → Hiển thị raw key 1 lần duy nhất (với Copy button)
├── Revoke key
│   • Confirm dialog
└── Pagination
```

### 7.4. Audit Logs (`/admin/audit`)

```
Chức năng:
├── Filter bar:
│   • Method (GET/POST/PUT/DELETE)
│   • Status Code
│   • Path
│   • User ID
│   • Date From / Date To
├── Table (50 entries/page):
│   • Timestamp, Method badge, Path, Status badge
│   • Duration, IP, User ID
└── Pagination + Clear Filters
```

### 7.5. System Metrics (`/admin/metrics`)

```
Chức năng:
├── 4 Metric Cards lớn:
│   • Users, Active Keys, Sessions, Messages
└── Refresh button
```

### 7.6. Request Tracing (`/admin/tracing`)

```
Chức năng:
├── Timeline cards (50 entries/page):
│   • Method badge, Endpoint, Status badge
│   • Duration, Request ID, Timestamp, User ID
└── Pagination
```

### 7.7. Data Pipeline (`/admin/pipeline`)

```
Chức năng:
├── Qdrant status badge (Up/Down/Partial/Unknown)
├── Collection cards:
│   • Name, Status badge
│   • Points count, Vectors count, Vector size
└── Warning panel khi Qdrant down
```

---

## 8. Bảng chức năng đầy đủ

### 8.1. Chức năng User

| # | Chức năng | Mô tả | Trạng thái |
|---|---|---|---|
| F01 | Đăng nhập | Email + password | ✅ Có |
| F02 | Đăng xuất | Logout button ở header | ✅ Có |
| F03 | Tạo conversation | "+ New" button | ✅ Có |
| F04 | Chọn conversation | Click trong sidebar | ✅ Có |
| F05 | Xóa conversation | Confirm dialog | ✅ Có |
| F06 | Gửi tin nhắn | Enter hoặc Send button | ✅ Có |
| F07 | Streaming response | Token-by-token | ✅ Có |
| F08 | Thinking steps | Tool call visualization | ✅ Có |
| F09 | Source citations | Expandable source cards | ✅ Có |
| F10 | Feedback | Like/dislike + text | ✅ Có |
| F11 | Edit message | Hover → edit → resend | ✅ Có |
| F12 | Regenerate | Re-run last prompt | ✅ Có |
| F13 | Stop streaming | Abort button | ✅ Có |
| F14 | Error handling | 6 loại error messages | ✅ Có |
| F15 | Dark mode | System preference | ✅ Có |

### 8.2. Chức năng Admin

| # | Chức năng | Mô tả | Trạng thái |
|---|---|---|---|
| A01 | Dashboard overview | Metrics + quick links | ✅ Có |
| A02 | Quản lý users | CRUD + activate/deactivate | ✅ Có |
| A03 | Quản lý API keys | Create + revoke | ✅ Có |
| A04 | Audit logs | Filter + pagination | ✅ Có |
| A05 | System metrics | Count cards | ✅ Có |
| A06 | Request tracing | Timeline cards | ✅ Có |
| A07 | Data pipeline | Qdrant status + collections | ✅ Có |

### 8.3. Chức năng cần thêm (Đề xuất)

| # | Chức năng | Priority | Mô tả |
|---|---|---|---|
| N01 | Landing page | P0 | Trang giới thiệu sản phẩm |
| N02 | Registration | P1 | Đăng ký tài khoản mới |
| N03 | Forgot password | P1 | Reset mật khẩu qua email |
| N04 | Prompt suggestions | P0 | Gợi ý prompts trên welcome screen |
| N05 | Search sessions | P1 | Tìm kiếm conversations |
| N06 | Copy response | P1 | Copy nội dung assistant |
| N07 | Export conversation | P2 | Export PDF/text |
| N08 | Multi-line input | P1 | Textarea auto-resize |
| N09 | Session grouping | P1 | Group by Today/Yesterday/7 days |
| N10 | Mobile responsive | P0 | Tối ưu mobile/tablet |
| N11 | Animations | P1 | Page/message transitions |
| N12 | Notification center | P2 | Thông báo hệ thống |
| N13 | Command palette | P2 | Ctrl+K quick actions |

---

## 9. Chat Flow — Chi tiết kỹ thuật

### 9.1. SSE Streaming Architecture

```
User → Input message
  │
  ▼
POST /api/proxy/sessions/{id}/messages
  │ (Lưu user message vào PostgreSQL)
  ▼
POST /api/proxy/chat/stream
  │ (SSE streaming)
  ▼
Backend processes:
  1. Semantic Router → Phân loại intent
  2. Agent Tool Call → GraphRAG Hybrid Search
     • Vector Search (Qdrant)
     • Graph Traversal (Neo4j)
     • Reranking (VBPL Reranker)
  3. Agent Reflection → Self-correction nếu rỗng
  4. Prompt Processing → Generate response
  │
  ▼
SSE Events gửi về frontend:
  • event: tool_call   → { tool_name, input, id }
  • event: tool_result → { id, output }
  • event: token       → { token }
  • event: done        → { session_id }
  • event: error       → { error, status }
```

### 9.2. Message Rendering Flow

```
Token events nhận được
  │
  ▼
Accumulate text → Update state
  │
  ▼
ReactMarkdown render:
  • Inline code → code với bg-slate-200
  • Code block → code block với bg-slate-900
  • Text khác → prose-sm styling
  │
  ▼
Done event → Finalize message
  │
  ▼
Parse sources từ markdown:
  • Pattern: - [Title](url)
  • Render SourceCard (expandable)
  │
  ▼
Render FeedbackButtons
```

---

## 10. Thành phần UI hiện tại

### 10.1. Layout Structure

```
┌─────────────────────────────────────────┐
│ Header (h-14)                           │
│ [☰]              [email] [role] [Logout]│
├──────────┬──────────────────────────────┤
│ Sidebar  │ Main Content                 │
│ (w-56)   │                              │
│          │                              │
│ [Logo]   │  Page-specific content       │
│          │                              │
│ Nav Items│                              │
│          │                              │
│          │                              │
└──────────┴──────────────────────────────┘
```

### 10.2. Chat Page Layout

```
┌──────────────────────────────────────────────────────┐
│ [☰] Chat                                    [Toggle] │ ← Chat header
├─────────┬────────────────────────────────────────────┤
│ Sidebar │ Messages Area (scrollable)                 │
│         │                                            │
│ [+ New] │  ┌──────────────────────────┐             │
│         │  │ User message (right)     │             │
│         │  │ ┌──────────────────────┐ │             │
│         │  │ │ Question text        │ │             │
│         │  │ └──────────────────────┘ │             │
│         │  └──────────────────────────┘             │
│ Session │  ┌──────────────────────────┐             │
│ 1       │  │ Assistant message (left) │             │
│ Session │  │ ┌──────────────────────┐ │             │
│ 2       │  │ │ Response (markdown)  │ │             │
│ Session │  │ │                      │ │             │
│ 3       │  │ │ Nguồn tham khảo:     │ │             │
│ ...     │  │ │ [Source 1 ▼]         │ │             │
│         │  │ │ [Source 2 ▼]         │ │             │
│         │  │ │                      │ │             │
│         │  │ │ 👍 👎                │ │             │
│         │  │ └──────────────────────┘ │             │
│         │  └──────────────────────────┘             │
│         │                                            │
│         │ ┌──────────────────────────────────────┐  │
│         │ │ [Type message...]    [Send/Stop/...] │  │
│         │ └──────────────────────────────────────┘  │
└─────────┴────────────────────────────────────────────┘
```

### 10.3. Design System hiện tại

| Token | Giá trị | Ghi chú |
|---|---|---|
| Primary color | `#2563eb` (blue-600) | Buttons, active states |
| Background (light) | `#f8fafc` (slate-50) | Page background |
| Background (dark) | `#020617` (slate-950) | Page background |
| Surface (light) | `#ffffff` | Cards, modals |
| Surface (dark) | `#0f172a` (slate-900) | Cards, modals |
| Border (light) | `#e2e8f0` (slate-200) | Dividers |
| Border (dark) | `#1e293b` (slate-800) | Dividers |
| Text primary | `#1e293b` / `#f1f5f9` | Headings, body |
| Text secondary | `#64748b` / `#94a3b4` | Metadata |
| Font family | System default | Tailwind sans-serif stack |
| Font size (body) | `0.875rem` (text-sm) | Default |
| Border radius | `0.5rem` (rounded-lg) | Buttons, inputs |
| Border radius (card) | `0.75rem` (rounded-xl) | Cards, modals |

---

## 11. Đánh giá UX hiện tại

### 11.1. Điểm mạnh

| # | Điểm mạnh | Chi tiết |
|---|---|---|
| 1 | **Streaming mượt mà** | Token-by-token, cảm giác thời gian thực |
| 2 | **Minh bạch** | Thinking steps hiển thị tool calls |
| 3 | **Traceability** | Source citations với link gốc |
| 4 | **Error handling tốt** | 6 loại error, tiếng Việt, có suggestion |
| 5 | **Dark mode đầy đủ** | Toàn bộ UI hỗ trợ |
| 6 | **Admin panel hoàn chỉnh** | 7 trang quản trị với đầy đủ CRUD |
| 7 | **Feedback system** | Like/dislike + text feedback |
| 8 | **Edit + Regenerate** | Flexibility trong conversation |

### 11.2. Điểm yếu

| # | Điểm yếu | Mức độ | Chi tiết |
|---|---|---|---|
| 1 | **Thiếu branding** | 🔴 Cao | Không logo, tên quá generic |
| 2 | **Emoji icons** | 🟡 Trung bình | Thay vì icon chuyên nghiệp |
| 3 | **Không có landing page** | 🔴 Cao | `/` trống rỗng |
| 4 | **Welcome screen đơn giản** | 🟡 Trung bình | Không prompt suggestions |
| 5 | **Mobile chưa tối ưu** | 🔴 Cao | Trải nghiệm mobile kém |
| 6 | **Không copy response** | 🟡 Trung bình | Tính năng cơ bản bị thiếu |
| 7 | **Không search sessions** | 🟡 Trung bình | Khó tìm conversation cũ |
| 8 | **Không animations** | 🟡 Trung bình | UI cảm giác "tĩnh" |
| 9 | **Login quá cơ bản** | 🟡 Trung bình | Thiếu registration, forgot password |
| 10 | **Input 1 dòng** | 🟡 Trung bình | Khó nhập câu hỏi dài |

---

## 12. Đề xuất cải thiện

### 12.1. P0 — Must Have (Ưu tiên cao nhất)

1. **Branding & Visual Identity**
   - Thiết kế logo cho Legal AI
   - Color scheme nhất quán (gợi ý: Blue + Violet accent)
   - Thay emoji bằng icon library (lucide-react đã có sẵn)
   - Typography system: Inter/Outfit cho headings

2. **Welcome Screen / Landing Page**
   - Welcome message với branding
   - Prompt suggestions (4-6 cards)
   - Onboarding tooltip cho first-time users

3. **Mobile Responsive**
   - Hamburger menu
   - Bottom sheet cho session list
   - Touch-friendly elements (min 44px)
   - Responsive breakpoints: 320px, 768px, 1024px, 1440px

### 12.2. P1 — Should Have

4. **Chat Enhancements**
   - Copy button cho assistant response
   - Multi-line textarea (auto-resize)
   - Session search
   - Session grouping (Today, Yesterday, Last 7 days)
   - Export conversation

5. **Login Enhancement**
   - Registration page
   - Forgot password flow
   - Redesigned login (tham khảo giao diện trong `static/index.html`)

6. **Animations & Transitions**
   - Page transitions
   - Message enter animations (slide + fade)
   - Sidebar collapse animation
   - Hover micro-interactions

### 12.3. P2 — Nice to Have

7. **Advanced Features**
   - Model/agent selector
   - File upload for context
   - Keyboard shortcuts (Ctrl+K)
   - Notification center

---

## 13. Wireframe Concept

### 13.1. Desktop — Chat Page

```
┌──────────────────────────────────────────────────────────────┐
│ 🏛️ Legal AI                         [🔔] [User ▼] [⚙️]      │
├────────────────┬─────────────────────────────────────────────┤
│                │                                             │
│ 🔍 Tìm kiếm... │  🏛️ Legal AI Assistant                     │
│                │  Chào bạn! Tôi có thể giúp gì?              │
│ ─ Hôm nay ─    │                                             │
│ ＋ Cuộc trò    │  ┌──────────┐ ┌──────────┐ ┌─────────────┐ │
│   chuyện mới   │  │ 📋 Tra   │ │ 📝 So    │ │ ⚖️ Hỏi về   │ │
│                │  │   cứu    │ │   sánh   │ │   luật      │ │
│ ○ Hỏi về quy   │  │   văn bản│ │   văn bản│ │             │ │
│   chế đào tạo  │  └──────────┘ └──────────┘ └─────────────┘ │
│ ○ So sánh      │                                             │
│   nghị định    │                                             │
│                │                                             │
│ ─ 7 ngày qua ─ │                                             │
│ ○ Tìm điều     │  ┌───────────────────────────────────────┐ │
│   khoản nghỉ   │ │ 📎  Nhập câu hỏi của bạn...      📤 Send│ │
│   phép         │ └───────────────────────────────────────┘ │
│ ○ Quyền lợi    │                                             │
│   giảng viên   │                                             │
│                │                                             │
├────────────────┴─────────────────────────────────────────────┤
│ Legal AI v0.1.0 · Documentation · Contact Support            │
└──────────────────────────────────────────────────────────────┘
```

### 13.2. Desktop — Chat trong conversation

```
┌──────────────────────────────────────────────────────────────┐
│ 🏛️ Legal AI    Hỏi về quy chế đào tạo    [🔔] [User ▼] [⚙️]│
├────────────────┬─────────────────────────────────────────────┤
│                │  💬 Cuộc trò chuyện                        │
│ 🔍 Tìm...      │                                             │
│                │  Bạn: Quy định về nghỉ phép của giảng viên? │
│ ＋ Mới         │  ─────────────────────────────────────────  │
│                │  AI: Theo Điều 12, Khoản 3 của Nghị định   │
│ ● Hỏi về quy   │  123/2024/NĐ-CP, giảng viên được nghỉ phép │
│   chế đào tạo  │  năm là 30 ngày...                         │
│ ○ So sánh NĐ   │                                             │
│ ○ Quyền lợi    │  ┌───────────────────────────────────┐     │
│                │  │ 📚 Nguồn tham khảo                │     │
│ ─ 30 ngày ─    │  │ ▸ Điều 12, Khoản 3 - Nghị định   │     │
│ ○ Hỏi về...    │  │ ▸ Quy chế nội bộ Trường ĐH XYZ   │     │
│                │  └───────────────────────────────────┘     │
│                │                                             │
│                │  [👍] [👎] [📋 Copy] [🔄 Regenerate]      │
│                │                                             │
│                │  ┌───────────────────────────────────────┐ │
│                │ │ 📎  Tiếp tục cuộc trò chuyện...  📤    │ │
│                │ └───────────────────────────────────────┘ │
└────────────────┴─────────────────────────────────────────────┘
```

### 13.3. Mobile — Chat Page

```
┌──────────────────────┐
│ ☰ Legal AI    [🔔👤] │
├──────────────────────┤
│                      │
│  Chào bạn! Tôi có    │
│  thể giúp gì?        │
│                      │
│  ┌────────┐ ┌──────┐│
│  │📋 Tra  │ │📝 So ││
│  │  cứu   │ │  sánh││
│  └────────┘ └──────┘│
│  ┌────────┐         │
│  │⚖️ Hỏi  │         │
│  │  về    │         │
│  └────────┘         │
│                      │
│  ┌────────────────┐ │
│  │ Nhập câu hỏi   │ │
│  │          📤    │ │
│  └────────────────┘ │
└──────────────────────┘

← Swipe để mở sidebar
```

---

## 14. Yêu cầu thiết kế

### 14.1. Branding

| Yêu cầu | Mô tả |
|---|---|
| Logo | Thiết kế logo cho "Legal AI" — gợi ý: hình khiên/cân công lý + AI symbol |
| Tên sản phẩm | "Legal AI" — Vietnam Educational Law Intelligence |
| Color palette | Primary: Blue, Accent: Violet, Support: Emerald/Amber/Red |
| Typography | Headings: Inter/Outfit, Body: Inter, Code: JetBrains Mono |

### 14.2. Design System

| Token | Yêu cầu |
|---|---|
| Spacing | 4px scale: 4, 8, 12, 16, 24, 32, 48, 64 |
| Border radius | sm: 4, md: 8, lg: 12, xl: 16, full: 9999 |
| Shadows | 3 levels: sm, md, lg |
| Transitions | 150ms ease-in-out cho hover, 300ms cho page |

### 14.3. Responsive Breakpoints

| Breakpoint | Width | Target |
|---|---|---|
| xs | 320px | Small mobile |
| sm | 640px | Mobile |
| md | 768px | Tablet |
| lg | 1024px | Small desktop |
| xl | 1280px | Desktop |
| 2xl | 1536px | Large desktop |

### 14.4. Accessibility (WCAG 2.1 AA)

| Yêu cầu | Mô tả |
|---|---|
| Color contrast | Minimum 4.5:1 cho text |
| Focus indicators | Visible focus rings |
| Keyboard navigation | Full keyboard support |
| Screen readers | ARIA labels đầy đủ |
| Touch targets | Minimum 44x44px |

---

## 15. Deliverables mong đợi

### 15.1. Từ team designer

| # | Deliverable | Định dạng | Ghi chú |
|---|---|---|---|
| D1 | **Brand Identity** | Figma / PDF | Logo, color palette, typography |
| D2 | **Design System** | Figma | Components, tokens, variants |
| D3 | **Wireframes** | Figma | All 10 pages (desktop + mobile) |
| D4 | **Hi-fi Mockups** | Figma | Final design cho tất cả pages |
| D5 | **Prototype** | Figma | Interactive prototype với flows |
| D6 | **Assets** | SVG / PNG | Icons, illustrations, logo |

### 15.2. Pages cần thiết kế

| # | Page | Breakpoints |
|---|---|---|
| 1 | Landing Page | Desktop + Mobile |
| 2 | Login | Desktop + Mobile |
| 3 | Registration | Desktop + Mobile |
| 4 | Forgot Password | Desktop + Mobile |
| 5 | Chat (empty/welcome) | Desktop + Mobile |
| 6 | Chat (in conversation) | Desktop + Mobile |
| 7 | Admin Dashboard | Desktop + Tablet |
| 8 | Admin Users | Desktop + Tablet |
| 9 | Admin Keys | Desktop + Tablet |
| 10 | Admin Audit | Desktop + Tablet |
| 11 | Admin Metrics | Desktop + Tablet |
| 12 | Admin Tracing | Desktop + Tablet |
| 13 | Admin Pipeline | Desktop + Tablet |

---

## Phụ lục

### A. Tài liệu tham khảo

| Tài liệu | Mô tả |
|---|---|
| `docs/architecture/overview.md` | Kiến trúc GraphRAG |
| `docs/overview/problem.md` | Problem statement |
| `docs/overview/mvp.md` | MVP Canvas |
| `docs/reference/api.md` | API Specification |
| `static/index.html` | Legacy frontend (tham khảo branding) |
| `static/index.css` | Legacy styles (tham khảo design) |

### B. Contact

- **Tech stack:** Next.js 16 + React 19 + Tailwind CSS 4
- **Backend:** FastAPI (Python) + PostgreSQL + Qdrant + Neo4j
- **Deployment:** Docker Compose

---

*Tài liệu này được tạo từ phân tích codebase thực tế. Mọi thông tin đều dựa trên mã nguồn hiện tại của dự án.*
