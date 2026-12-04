# Research 02: User Flows & Admin Flows

## 1. Tổng quan hệ thống

```
┌─────────────────────────────────────────────────────┐
│                    Frontend (Next.js)                 │
│  ┌──────────┐  ┌──────────┐  ┌────────────────────┐ │
│  │ /login   │  │ /chat    │  │ /admin/* (7 pages) │ │
│  └────┬─────┘  └────┬─────┘  └────────┬───────────┘ │
│       │              │                 │             │
│       └──────────────┴─────────────────┘             │
│                      │                                │
│              API Proxy (/api/proxy/*)                 │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────┴───────────────────────────────┐
│              Backend (FastAPI)                         │
│  ┌───────────┐ ┌───────────┐ ┌──────────────────┐   │
│  │ Auth API  │ │ Chat API  │ │ Admin API        │   │
│  │           │ │ (SSE)     │ │ (users, keys,    │   │
│  │           │ │           │ │  audit, metrics, │   │
│  │           │ │           │ │  tracing, pipe)  │   │
│  └───────────┘ └───────────┘ └──────────────────┘   │
│                                                      │
│  ┌──────────┐ ┌────────┐ ┌────────┐ ┌──────────┐   │
│  │PostgreSQL│ │ Qdrant │ │ Neo4j  │ │ Redis    │   │
│  │          │ │(Vector)│ │(Graph) │ │ (Cache)  │   │
│  └──────────┘ └────────┘ └────────┘ └──────────┘   │
└──────────────────────────────────────────────────────┘
```

## 2. User Journey (Người dùng thường)

### 2.1. Flow đăng nhập

```
[Người dùng mở website]
         │
         ▼
┌─────────────────────┐
│   URL: /            │
│   Middleware check: │
│   Có cookie?        │
└────────┬────────────┘
         │
    ┌────┴────┐
    │ Có      │ Không
    ▼         ▼
┌────────┐  ┌──────────────┐
│Check   │  │  /login      │
│role    │  │              │
└───┬────┘  │  ┌─────────┐ │
    │       │  │ Email   │ │
┌───┴───┐   │  │ Password│ │
│Admin  │User│  │ Submit  │ │
│→/admin│→/chat│ └────┬────┘ │
└───────┴────┘      │       │
               ┌────┴───────┐
               │POST /api/  │
               │auth/login  │
               └────┬───────┘
                    │
               ┌────┴────┐
               │ OK  │Fail│
               ▼     ▼   │
            ┌─────┐ ┌──────┐
            │GET   │ │Error │
            │/api/auth/me│ │show │
            └──┬───┘ └──────┘
               │
          ┌────┴────┐
          │role?    │
          ▼         ▼
       Admin      User
       /admin     /chat
```

### 2.2. Flow chat chính

```
[User vào /chat]
       │
       ▼
┌──────────────────────────────────┐
│  Dashboard Layout loaded          │
│  ┌────────┬─────────────────────┐│
│  │Sidebar │ Main Chat Area      ││
│  │        │                     ││
│  │• Sessions│ ┌───────────────┐ ││
│  │  list   │ │ Empty state:  │ ││
│  │• +New   │ │ "Start a      │ ││
│  │         │ │  conversation"│ ││
│  │         │ └───────────────┘ ││
│  │         │                   ││
│  │         │ ┌───────────────┐ ││
│  │         │ │ Input field   │ ││
│  │         │ │ [Send] button │ ││
│  │         │ └───────────────┘ ││
│  └────────┴─────────────────────┘│
└──────────────────────────────────┘
       │
       ▼  User nhấn "+ New"
┌──────────────────────────┐
│  prompt("Session title") │
│  → POST /sessions/       │
│  → Session mới tạo       │
│  → Select session        │
└──────────┬───────────────┘
           │
           ▼  User nhập message + Enter
┌──────────────────────────────────────────┐
│  1. POST /sessions/{id}/messages         │
│     → Lưu user message vào DB            │
│     → Hiển thị ngay trong UI             │
│                                          │
│  2. POST /api/proxy/chat/stream          │
│     → Bắt đầu SSE stream                 │
│     → Token-by-token rendering           │
│     → "Assistant is typing..." indicator │
│                                          │
│  3. Trong quá trình streaming:           │
│     • Thinking Steps hiển thị tool calls │
│       - Đang chạy: 💙 spinner            │
│       • Đã xong: ✅ checkmark (gạch ngang)│
│                                          │
│  4. Khi done:                            │
│     • Hiển thị source cards (nếu có)     │
│     • Hiển thị feedback buttons (👍👎)    │
│     • Input field mở lại                  │
│     • [Send] + [Regenerate] buttons      │
└──────────────────────────────────────────┘
```

### 2.3. Flow quản lý Session

```
Sidebar (Session List)
├── Hiển thị tất cả sessions từ GET /sessions/
├── Click session → Load messages từ GET /sessions/{id}/messages
├── "+ New" → Prompt title → POST /sessions/ → Select mới
└── Hover session → Hiện "×" delete button
    └── Click × → confirm("Delete?") → DELETE /sessions/{id}
```

### 2.4. Flow chỉnh sửa message

```
User hover vào message của mình
       │
       ▼
[Nút Edit (✏️) hiện lên]
       │
       ▼
[Click Edit → Input chuyển sang chế độ edit]
       │
       ▼
[Sửa nội dung → Enter để gửi]
       │
       ▼
1. Xóa tất cả messages sau message đã sửa
2. Gửi message mới với nội dung đã sửa
3. Stream response mới
```

### 2.5. Flow feedback

```
Assistant response xong
       │
       ▼
[Hiển thị 👍 👎 buttons]
       │
       ▼
User click 👍 hoặc 👎
       │
       ▼
┌──────────────────────────────┐
│  PATCH /sessions/{id}/       │
│  messages/{msgId}/feedback   │
│  Body: { feedback: 1|-1 }    │
└──────────┬───────────────────┘
           │
           ▼
[Hiện textarea tùy chọn]
│ "Bạn thích điều gì?" hoặc    │
│ "Góp ý để cải thiện?"        │
└──────────┬───────────────────┘
           │
           ▼
User nhập text (optional) → Gửi
       │
       ▼
PATCH với feedback_text
```

### 2.6. Flow xử lý lỗi

```
Error xảy ra trong quá trình streaming
       │
       ▼
┌───────────────────────────────────┐
│  Error Classification:            │
│                                   │
│  • no_session_selected (401)      │
│  • network_error (connection)     │
│  • backend_unreachable (503,502)  │
│  • llm_timeout (504)             │
│  • empty_search_result (404)      │
│  • generic (other)               │
│                                   │
│  Mỗi loại có: emoji, message,     │
│  suggestion riêng bằng tiếng Việt │
└───────────────────────────────────┘
```

## 3. Admin Journey

### 3.1. Tổng quan Admin

Admin có **7 trang** quản trị, tất cả đều nằm trong route group `/admin/*`.

```
/admin (Dashboard Overview)
├── Metrics cards (Users, Keys, Sessions, Messages)
├── Pipeline status (Qdrant)
├── Quick links (6 management panels)
└── Recent audit logs (5 entries → "View all")

/admin/users → Quản lý Users
├── Table: Email, Role, Status, Created At, Actions
├── Create User (modal: email, password, role, active)
├── Edit User (modal: role, active)
├── Activate/Deactivate (confirm dialog)
└── Pagination (20 users/page)

/admin/keys → Quản lý API Keys
├── Table: Key ID, User Email, Name, Status, Created At, Actions
├── Create Key (modal: select user, optional name)
│   └── Raw key display (1-time, với Copy button)
├── Revoke Key (confirm dialog)
└── Pagination (20 keys/page)

/admin/audit → Audit Logs
├── Filter bar: Method, Status Code, Path, User ID, Date range
├── Table: Timestamp, Method, Path, Status, Duration, IP, User ID
└── Pagination (50 entries/page)

/admin/metrics → System Metrics
├── 4 Metric Cards: Users, Active Keys, Sessions, Messages
└── Refresh button

/admin/tracing → Request Tracing
├── Timeline cards: Method, Endpoint, Status, Duration, Request ID, Timestamp
└── Pagination (50 entries/page)

/admin/pipeline → Data Pipeline
├── Qdrant status badge (Up/Down/Partial/Unknown)
├── Collection cards: Name, Points, Vectors, Vector Size
└── Warning panels khi Qdrant down/unknown
```

### 3.2. Admin Flow chi tiết

```
[Admin login] → /admin (Dashboard)
       │
       ├───→ /admin/users
       │        ├── Create User → Form → POST
       │        ├── Edit User → Modal → PUT
       │        └── Toggle Active → Confirm → PUT
       │
       ├───→ /admin/keys
       │        ├── Create Key → Select user → POST
       │        │   └── Show raw key (1-time)
       │        └── Revoke Key → Confirm → DELETE
       │
       ├───→ /admin/audit
       │        └── Apply Filters → GET với params
       │
       ├───→ /admin/metrics
       │        └── Refresh → GET
       │
       ├───→ /admin/tracing
       │        └── Refresh → GET
       │
       └───→ /admin/pipeline
                └── Refresh → GET
```

### 3.3. Role-based Access Control

```
┌─────────────────────────────────────────┐
│            Route Access Matrix          │
├──────────────┬─────────┬────────────────┤
│ Route        │ User    │ Admin          │
├──────────────┼─────────┼────────────────┤
│ /login       │ ✅      │ ✅             │
│ /chat        │ ✅      │ ✅             │
│ /admin       │ ❌→/chat│ ✅             │
│ /admin/users │ ❌→/chat│ ✅             │
│ /admin/keys  │ ❌→/chat│ ✅             │
│ /admin/audit │ ❌→/chat│ ✅             │
│ /admin/metrics│❌→/chat│ ✅             │
│ /admin/tracing│❌→/chat│ ✅             │
│ /admin/pipeline│❌→/chat│ ✅            │
└──────────────┴─────────┴────────────────┘
```

## 4. Data Flow Architecture

### 4.1. Client → Backend Communication

```
┌─────────────────────────────────────────────────────┐
│  Frontend (Browser)                                  │
│                                                      │
│  React Components                                    │
│       │                                              │
│       ▼                                              │
│  Custom Hooks (useChat, useSessions, useUsers...)   │
│       │                                              │
│       ▼                                              │
│  fetch() → /api/proxy/*  (Next.js proxy routes)     │
│       │         │                                    │
│       │         ├─ /api/proxy/chat/stream → SSE     │
│       │         └─ /api/proxy/[...path] → REST      │
│       ▼                                              │
│  State Management (useState, useCallback)            │
│       │                                              │
│       ▼                                              │
│  UI Rendering                                        │
└─────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────┐
│  Backend (FastAPI)                                   │
│                                                      │
│  REST API endpoints:                                 │
│  • POST /api/sessions/ → tạo session                 │
│  • GET /api/sessions/ → danh sách sessions           │
│  • GET /api/sessions/{id}/messages → messages        │
│  • POST /api/sessions/{id}/messages → gửi message    │
│  • PATCH .../feedback → cập nhật feedback            │
│  • DELETE /api/sessions/{id} → xóa session           │
│  • POST /api/auth/login → đăng nhập                  │
│  • POST /api/auth/logout → đăng xuất                 │
│  • GET /api/auth/me → thông tin user                 │
│                                                      │
│  Admin API endpoints:                                │
│  • CRUD /api/admin/users                             │
│  • CRUD /api/admin/keys                              │
│  • GET /api/admin/audit-logs                         │
│  • GET /api/admin/metrics                            │
│  • GET /api/admin/tracing                            │
│  • GET /api/admin/pipeline                           │
│                                                      │
│  SSE endpoint:                                       │
│  • POST /api/chat/stream → streaming response        │
└─────────────────────────────────────────────────────┘
```

### 4.2. SSE Event Types

Backend gửi các SSE events sau:

| Event | Mô tả | Data fields |
|---|---|---|
| `token` | Token text của response | `token: string` |
| `done` | Kết thúc streaming | `session_id: string` |
| `error` | Lỗi xảy ra | `error: string`, `status: number` |
| `tool_call` | Agent gọi tool | `tool_name`, `input`, `id` |
| `tool_result` | Tool trả về kết quả | `id`, `output` |

## 5. Component Hierarchy

```
App
├── Root Layout
│   └── <Outlet /> (route content)
│
├── /login
│   └── LoginPage (standalone, no shell)
│       ├── Email input
│       ├── Password input
│       └── Submit button
│
└── /(dashboard)
    └── DashboardShell
        ├── Sidebar
        │   ├── Logo/Title
        │   └── Nav Items (role-based)
        ├── Header
        │   ├── Toggle sidebar
        │   ├── User email + role
        │   └── Logout button
        └── Main Content (<Outlet />)
            ├── /chat
            │   ├── ChatPage
            │   │   ├── Session Sidebar
            │   │   │   ├── "+ New" button
            │   │   │   └── Session list
            │   │   ├── Chat Header
            │   │   │   └── Toggle sidebar + Title
            │   │   ├── Messages Area
            │   │   │   ├── Empty state
            │   │   │   ├── User Message (right-aligned)
            │   │   │   │   └── Edit button (hover)
            │   │   │   ├── Assistant Message (left-aligned)
            │   │   │   │   ├── ReactMarkdown content
            │   │   │   │   ├── ThinkingStepsList (streaming)
            │   │   │   │   ├── SourceCards (after streaming)
            │   │   │   │   └── FeedbackButtons
            │   │   │   ├── TypingIndicator
            │   │   │   └── ErrorMessage
            │   │   └── Input Area
            │   │       ├── Text input
            │   │       ├── Send button
            │   │       ├── Stop button (streaming)
            │   │       ├── Regenerate button
            │   │       └── Cancel button (editing)
            │   └── Toast notifications
            │
            └── /admin/*
                ├── /admin → AdminPage
                ├── /admin/users → UsersAdminPage
                ├── /admin/keys → KeysAdminPage
                ├── /admin/audit → AuditLogsPage
                ├── /admin/metrics → MetricsAdminPage
                ├── /admin/tracing → TracingPage
                └── /admin/pipeline → PipelineAdminPage
```
