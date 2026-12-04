# Research 01: Frontend Codebase Analysis

## Tổng quan công nghệ

| Thành phần | Công nghệ | Version |
|---|---|---|
| Framework | Next.js (App Router) | 16.2.4 |
| UI Library | React | 19.2.5 |
| Styling | Tailwind CSS | 4.2.4 |
| Component primitives | shadcn/ui + base-ui/react | latest |
| Icons | lucide-react | 1.11.0 |
| Markdown rendering | react-markdown | 10.1.0 |
| Auth | jose (JWT) | 6.2.3 |
| Language | TypeScript | 6.0.3 |
| HTTP client | fetch API + axios | native |
| E2E Testing | Playwright | 1.59.1 |

## Cấu trúc thư mục

```
web/
├── app/                          # Next.js App Router
│   ├── layout.tsx                # Root layout (HTML shell)
│   ├── globals.css               # Global styles (Tailwind)
│   ├── page.tsx                  # Root page → redirect (trống, middleware xử lý)
│   ├── favicon.ico
│   ├── login/page.tsx            # Trang đăng nhập
│   ├── (dashboard)/              # Route group — có layout chung
│   │   ├── layout.tsx            # DashboardShell (sidebar + header + main)
│   │   ├── chat/page.tsx         # Trang chat chính (~800 dòng)
│   │   └── admin/                # Admin area (7 trang)
│   │       ├── page.tsx          # Admin dashboard (overview)
│   │       ├── users/page.tsx    # Quản lý users
│   │       ├── keys/page.tsx     # Quản lý API keys
│   │       ├── audit/page.tsx    # Audit logs
│   │       ├── metrics/page.tsx  # System metrics
│   │       ├── tracing/page.tsx  # Request tracing
│   │       └── pipeline/page.tsx # Data pipeline (Qdrant)
│   └── api/                      # API routes (Next.js proxy)
│       ├── auth/login/route.ts   # Proxy đăng nhập
│       ├── auth/logout/route.ts  # Proxy đăng xuất
│       ├── me/route.ts           # Thông tin user hiện tại
│       ├── proxy/chat/stream/    # SSE streaming proxy
│       └── proxy/[...path]/      # Generic API proxy → FastAPI backend
├── components/
│   ├── DashboardShell.tsx        # Shell layout cho dashboard
│   ├── Header.tsx                # Header (email, role, logout)
│   ├── Sidebar.tsx               # Sidebar navigation
│   ├── Toast.tsx                 # Toast notifications
│   ├── LoadingSkeleton.tsx       # Loading skeleton
│   └── ui/button.tsx             # shadcn/ui button
├── lib/
│   ├── admin-api.ts              # Admin API client (users, keys, audit, ...)
│   ├── api/client.ts             # Base API client
│   ├── api/types.ts              # Shared TypeScript types
│   ├── auth.ts                   # JWT auth utilities
│   ├── hooks/                    # React custom hooks
│   │   ├── useApi.ts             # Generic API hook
│   │   ├── useChat.ts            # Chat hook (SSE streaming)
│   │   ├── useSessions.ts        # Session management hooks
│   │   ├── useUsers.ts           # User management hooks
│   │   ├── useKeys.ts            # API key hooks
│   │   ├── useAuditLogs.ts       # Audit log hooks
│   │   ├── useMetrics.ts         # Metrics hooks
│   │   ├── useTracing.ts         # Tracing hooks
│   │   └── useDataPipeline.ts    # Qdrant pipeline hooks
│   └── utils.ts                  # Utility functions
├── public/                       # Static assets
├── proxy.ts                      # Next.js middleware (auth guard)
└── static/                       # Legacy frontend (vanilla HTML/CSS/JS)
    ├── index.html                # Legacy login + dashboard
    └── index.css                 # Legacy styles
```

## Danh sách các trang (Routes)

### Public Routes
| Route | Mô tả | Trạng thái |
|---|---|---| protected |
| `/` | Root → redirect | ✅ Auth → `/admin` hoặc `/chat`; Unauth → `/login` |
| `/login` | Trang đăng nhập | ✅ Form email/password |

### User Routes (cần đăng nhập)
| Route | Mô tả | Ghi chú |
|---|---|---|
| `/chat` | Trang chat chính | Sidebar sessions + chat area + input |

### Admin Routes (cần role=admin)
| Route | Mô tả | Ghi chú |
|---|---|---|
| `/admin` | Admin dashboard overview | Metrics + quick links + recent audit |
| `/admin/users` | Quản lý users | CRUD, pagination, activate/deactivate |
| `/admin/keys` | Quản lý API keys | Create, revoke, pagination |
| `/admin/audit` | Audit logs | Filter (method, status, path, date, user) |
| `/admin/metrics` | System metrics | User/Key/Session/Message counts |
| `/admin/tracing` | Request tracing | Timeline cards với method, status, duration |
| `/admin/pipeline` | Data pipeline status | Qdrant collections + status |

### API Proxy Routes
| Route | Mô tả |
|---|---|
| `/api/auth/login` | Proxy → FastAPI login |
| `/api/auth/logout` | Proxy → FastAPI logout |
| `/api/auth/me` | Thông tin user hiện tại |
| `/api/proxy/chat/stream` | SSE streaming proxy |
| `/api/proxy/[...path]` | Generic proxy → FastAPI backend |

## Authentication Flow

```
1. User vào / → Middleware kiểm tra cookie "session"
2. Không có cookie → redirect /login
3. Nhập email + password → POST /api/auth/login
4. Backend tạo JWT session cookie (HttpOnly)
5. GET /api/auth/me → lấy role (admin/user)
6. Redirect theo role: admin → /admin, user → /chat
7. Logout → POST /api/auth/logout → redirect /login
```

**Middleware (proxy.ts):**
- Protected routes: `/chat`, `/admin`
- Admin-only routes: `/admin/*`
- Cookie name: `session`
- Header injection: `x-user-email`, `x-user-role`

## Design System hiện tại

### Colors
- **Primary:** `blue-600` (#2563eb) — buttons, active states
- **Background:** `slate-50` (light), `slate-950` (dark)
- **Surface:** `white` (light), `slate-900` (dark)
- **Borders:** `slate-200` (light), `slate-800` (dark)
- **Text:** `slate-800`/`slate-700` (primary), `slate-500`/`slate-400` (secondary)
- **Status:** green (success), red (error), amber (warning), blue (info)

### Typography
- Font: System default (Tailwind sans-serif stack)
- Heading sizes: `text-2xl`, `text-xl`, `text-lg`
- Body: `text-sm` (default), `text-xs` (metadata)

### Components
- **Buttons:** Rounded (`rounded-lg`), primary (`bg-blue-600`), secondary (border)
- **Cards:** `rounded-xl border shadow-sm`
- **Tables:** Border-collapse, alternating hover rows
- **Modals:** Fixed overlay with `bg-black/50`
- **Badges:** `rounded-full` with color-coded backgrounds
- **Inputs:** `rounded-lg border` with focus ring

### Dark Mode
- ✅ Fully supported via `dark:` Tailwind classes
- Toggle: Chưa có — phụ thuộc vào system preference (qua `prefers-color-scheme`)

## Legacy Frontend (`static/index.html`)

File `static/index.html` (48KB) chứa một giao diện vanilla JS hoàn chỉnh với:
- Login page thiết kế "pro" hơn (dark theme, gradient, glassmorphism)
- Dashboard với sidebar, chat area
- Branding "Legal AI - Vietnam Educational Law Intelligence"
- Sử dụng font Inter + Outfit
- CSS riêng trong `static/index.css` (14KB)

**Ghi chú:** Đây có vẻ là phiên bản frontend cũ hơn, hiện tại Next.js app (`web/`) đang được sử dụng chính.

## Điểm mạnh của codebase hiện tại

1. ✅ **SSE Streaming** — Token-by-token rendering cho chat responses
2. ✅ **Thinking Steps** — Hiển thị agent tool calls đang chạy (spinner) và đã xong (checkmark)
3. ✅ **Source Cards** — Hiển thị nguồn tham khảo có thể mở rộng
4. ✅ **Feedback System** — Like/dislike + text feedback cho mỗi response
5. ✅ **Error Classification** — 6 loại error với message + suggestion riêng
6. ✅ **Edit Messages** — Sửa tin nhắn user đã gửi và regenerate
7. ✅ **Dark Mode** — Toàn bộ UI hỗ trợ dark mode
8. ✅ **Type Safety** — TypeScript贯穿 toàn bộ
9. ✅ **Admin Panel đầy đủ** — 7 trang quản trị
10. ✅ **Auth Middleware** — Route protection, role-based access

## Điểm yếu / Cơ hội cải thiện

1. ❌ **Thiếu branding** — Không có logo, tên sản phẩm nhất quán
2. ❌ **Emoji icons** — Dùng emoji thay vì icon library (trừ lucide-react trong chat)
3. ❌ **Trang chủ trống** — `/` chỉ redirect, không có landing page
4. ❌ **Responsive còn hạn chế** — Sidebar chỉ có `max-md:absolute`, chưa tối ưu mobile
5. ❌ **Không có onboarding** — User mới vào không có hướng dẫn
6. ❌ **Chat page quá lớn** — ~800 dòng trong 1 file, khó maintain
7. ❌ **Không có welcome suggestions** — Không có prompt suggestions cho user mới
8. ❌ **Không có copy button** — Không thể copy nội dung assistant response
9. ❌ **Không có search sessions** — Session sidebar không có tìm kiếm
10. ❌ **Không có export** — Không thể export conversation
11. ❌ **Trang login cơ bản** — Thiếu social login, forgot password, registration
12. ❌ **Không có animations** — Không có transition effects giữa các trang
