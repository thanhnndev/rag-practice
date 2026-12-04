# Research 03: UX Assessment & Redesign Suggestions

## 1. UX Assessment — Điểm mạnh hiện tại

### 1.1. Chat Experience
| Feature | Đánh giá | Ghi chú |
|---|---|---|
| **SSE Streaming** | ✅ Tốt | Token-by-token, cảm giác response thời gian thực |
| **Thinking Steps** | ✅ Tốt | Hiển thị tool calls — minh bạch agent hoạt động |
| **Source Cards** | ✅ Tốt | Expandable, có link gốc — traceability cao |
| **Error Messages** | ✅ Tốt | 6 loại error, tiếng Việt, có suggestion |
| **Edit Message** | ✅ Tốt | Hover → edit → branch conversation |
| **Feedback** | ✅ Tốt | Like/dislike + text feedback |
| **Regenerate** | ✅ Tốt | Re-run với cùng prompt |
| **Abort streaming** | ✅ Tốt | Stop button khi đang streaming |

### 1.2. Admin Experience
| Feature | Đánh giá | Ghi chú |
|---|---|---|
| **Dashboard Overview** | ✅ Tốt | Metrics + quick links + recent audit |
| **Pagination** | ✅ Tốt | Tất cả trang đều có |
| **Loading States** | ✅ Tốt | Skeleton loaders |
| **Error States** | ✅ Tốt | Error message + retry button |
| **Empty States** | ✅ Tốt | Hướng dẫn khi không có dữ liệu |
| **Filter (Audit)** | ✅ Tốt | 6 filters: method, status, path, user, date range |
| **Confirm Dialogs** | ✅ Tốt | Trước khi delete/revoke/deactivate |

### 1.3. Technical Foundation
| Feature | Đánh giá | Ghi chú |
|---|---|---|
| **Dark Mode** | ✅ Tốt | Toàn bộ UI hỗ trợ |
| **TypeScript** | ✅ Tốt | Type safety贯穿 |
| **Role-based Access** | ✅ Tốt | Middleware + UI filtering |
| **Session Cookie** | ✅ Tốt | HttpOnly, secure |

## 2. UX Assessment — Điểm yếu & Cơ hội cải thiện

### 2.1. Visual Design (Ưu tiên cao)

| Vấn đề | Mức độ | Mô tả |
|---|---|---|
| **Thiếu branding** | 🔴 Cao | Không có logo, không có tên sản phẩm rõ ràng. Sidebar chỉ "AI Assistant" — quá generic |
| **Emoji icons** | 🟡 Trung bình | Sidebar dùng emoji (💬👥🔑📋📊🔍🔄) thay vì icon chuyên nghiệp |
| **Landing page trống** | 🔴 Cao | `/` chỉ redirect — không có trang giới thiệu sản phẩm |
| **Login page cơ bản** | 🟡 Trung bình | Chỉ có form email/password — thiếu registration, forgot password |
| **Không có animations** | 🟡 Trung bình | Không có transition, page animation, hover effects (ngoài bg color) |
| **Welcome screen đơn giản** | 🟡 Trung bình | "Start a conversation" — quá đơn giản, không có prompt suggestions |

### 2.2. Chat UX (Ưu tiên cao)

| Vấn đề | Mức độ | Mô tả |
|---|---|---|
| **Không có prompt suggestions** | 🔴 Cao | User mới không có gợi ý để bắt đầu |
| **Không copy response** | 🟡 Trung bình | Không có nút copy nội dung assistant |
| **Không export conversation** | 🟡 Trung bình | Không thể export chat dưới dạng PDF/text |
| **Không search sessions** | 🟡 Trung bình | Sidebar không có tìm kiếm khi có nhiều sessions |
| **Session không có timestamp** | 🟡 Trung bình | Chỉ hiển thị title — không biết session nào mới/cũ |
| **Không có model selector** | 🟠 Thấp | Không thể chọn model/agent khác nhau |
| **Không có file upload** | 🟠 Thấp | Không thể upload document để hỏi |
| **Input chỉ 1 dòng** | 🟡 Trung bình | textarea 1 dòng — неудобно cho câu hỏi dài |

### 2.3. Admin UX (Ưu tiên trung bình)

| Vấn đề | Mức độ | Mô tả |
|---|---|---|
| **Không có bulk actions** | 🟡 Trung bình | Không thể select multiple users để deactivate |
| **Không có search** | 🟡 Trung bình | Không tìm kiếm user/key/audit log |
| **Không có sort** | 🟠 Thấp | Không sắp xếp theo cột |
| **Audit log không detail** | 🟡 Trung bình | Không xem request/response body |
| **Không có notification center** | 🟠 Thấp | Không thông báo realtime |

### 2.4. Responsive & Accessibility

| Vấn đề | Mức độ | Mô tả |
|---|---|---|
| **Mobile chưa tối ưu** | 🔴 Cao | Sidebar chỉ `max-md:absolute` — trải nghiệm mobile kém |
| **Không có mobile nav** | 🔴 Cao | Không hamburger menu cho mobile |
| **Touch targets nhỏ** | 🟡 Trung bình | Buttons `text-xs` — khó tap trên mobile |
| **Keyboard navigation** | 🟡 Trung bình | Chưa test full keyboard support |
| **Screen reader** | 🟡 Trung bình | Có `aria-label` ở một số nơi nhưng chưa đầy đủ |

## 3. So sánh với AI Chatbot UI phổ biến

### 3.1. ChatGPT (OpenAI)
| Feature | ChatGPT | Hiện tại | Gap |
|---|---|---|---|
| Sidebar sessions | ✅ Có, với search, group | ✅ Có, cơ bản | 🟡 Thiếu search, group |
| Welcome screen | ✅ Gợi ý prompts | ❌ Đơn giản | 🔴 |
| Model selector | ✅ Có | ❌ Không | 🔴 |
| File upload | ✅ Có | ❌ Không | 🔴 |
| Copy response | ✅ Có | ❌ Không | 🟡 |
| Share conversation | ✅ Có | ❌ Không | 🟡 |
| Voice input | ✅ Có | ❌ Không | 🟠 |

### 3.2. Claude (Anthropic)
| Feature | Claude | Hiện tại | Gap |
|---|---|---|---|
| Project-based chat | ✅ Có | ❌ Không | 🟡 |
| Artifacts panel | ✅ Có | ❌ Không | 🟠 |
| Thinking steps | ✅ Có (detailed) | ✅ Có (basic) | 🟡 Có thể cải thiện |
| Source citations | ✅ Có | ✅ Có | ✅ |
| Branding | ✅ Mạnh mẽ | ❌ Thiếu | 🔴 |

### 3.3. Gemini (Google)
| Feature | Gemini | Hiện tại | Gap |
|---|---|---|---|
| Google integration | ✅ Có | ❌ Không | N/A |
| Image input | ✅ Có | ❌ Không | 🟠 |
| Response actions | ✅ Copy, regenerate | ✅ Regenerate | 🟡 Thiếu copy |
| Activity history | ✅ Có | ✅ Có | ✅ |

## 4. Đề xuất Redesign — Priority Matrix

### P0 — Must Have (Thiết kế lại ngay)

1. **Branding & Visual Identity**
   - Logo, tên sản phẩm, color scheme nhất quán
   - Design system hoàn chỉnh (spacing, typography, colors, shadows)
   - Replace emoji icons với icon library (lucide-react đã có sẵn)

2. **Welcome Screen / Landing Page**
   - Trang chủ giới thiệu sản phẩm
   - Welcome screen với prompt suggestions
   - Onboarding flow cho user mới

3. **Mobile Responsive**
   - Hamburger menu cho mobile
   - Bottom sheet cho session list
   - Touch-friendly UI elements

### P1 — Should Have

4. **Chat Enhancements**
   - Copy response button
   - Multi-line textarea (auto-resize)
   - Session search
   - Session timestamp grouping (Today, Yesterday, Last 7 days)
   - Export conversation (PDF/text)

5. **Login Enhancement**
   - Registration page
   - Forgot password flow
   - Redesigned login (tham khảo `static/index.html` — giao diện pro hơn)

6. **Animation & Transitions**
   - Page transitions
   - Message enter animations
   - Sidebar collapse animation
   - Hover micro-interactions

### P2 — Nice to Have

7. **Advanced Features**
   - Model/agent selector
   - File upload for context
   - Voice input
   - Keyboard shortcuts (Ctrl+K command palette)
   - Notification center

8. **Admin Enhancements**
   - Bulk actions
   - Search & sort
   - Audit log detail view
   - Dashboard charts (trends over time)

## 5. Đề xuất Design System

### 5.1. Color Palette (Gợi ý)

```
Primary:    #3B82F6 (Blue 500) — hiện tại dùng Blue 600
Secondary:  #8B5CF6 (Violet 500) — cho accents
Success:    #10B981 (Emerald 500)
Warning:    #F59E0B (Amber 500)
Error:      #EF4444 (Red 500)
Info:       #06B6D4 (Cyan 500)

Background: #FAFAFA (light) / #0F172A (dark)
Surface:    #FFFFFF (light) / #1E293B (dark)
```

### 5.2. Typography

```
Headings: Inter hoặc Outfit (đã có trong static/index.html)
Body: Inter
Monospace: JetBrains Mono (cho code blocks)
```

### 5.3. Spacing Scale

```
4px, 8px, 12px, 16px, 24px, 32px, 48px, 64px
```

### 5.4. Border Radius

```
sm: 4px, md: 8px, lg: 12px, xl: 16px, full: 9999px
```

## 6. Đề xuất Layout mới (Wireframe Concept)

### 6.1. Desktop Layout

```
┌──────────────────────────────────────────────────────────┐
│ [Logo]  Legal AI                    [User ▼] [Settings]  │ ← Header
├──────────┬───────────────────────────────────────────────┤
│          │                                               │
│ 🔍Search │  ┌───────────────────────────────────────┐    │
│          │  │                                       │    │
│ ─Today─  │  │  Welcome! How can I help you?         │    │
│ ○ New    │  │                                       │    │
│ ○ Session│  │  ┌─────────┐ ┌─────────┐ ┌────────┐  │    │
│          │  │  │📋 Tra   │ │📝 So    │ │⚖️ Hỏi  │  │    │
│ ─7 ngày─ │  │  │  cứu    │ │  sánh   │ │  về    │  │    │
│ ○ Ses... │  │  │  văn bản│ │  văn bản│ │  luật  │  │    │
│ ○ Ses... │  │  └─────────┘ └─────────┘ └────────┘  │    │
│          │  │                                       │    │
│ ─30 ngày─│  │                                       │    │
│ ○ Ses... │  │                                       │    │
│          │  └───────────────────────────────────────┘    │
│          │                                               │
│          │  ┌───────────────────────────────────────┐    │
│          │  │ 📎 Type a message...           [Send] │    │
│          │  └───────────────────────────────────────┘    │
│          │                                               │
├──────────┴───────────────────────────────────────────────┤
│ Footer: Powered by Legal AI · v0.1.0                    │
└──────────────────────────────────────────────────────────┘
```

### 6.2. Mobile Layout

```
┌──────────────────────┐
│ ☰ Legal AI    [👤]  │ ← Header
├──────────────────────┤
│                      │
│  Welcome! How can    │
│  I help you?         │
│                      │
│  ┌──────┐ ┌──────┐  │
│  │📋 Tra│ │📝 So  │  │
│  │  cứu │ │  sánh │  │
│  └──────┘ └──────┘  │
│  ┌──────┐            │
│  │⚖️ Hỏi│            │
│  │  về  │            │
│  └──────┘            │
│                      │
│  ┌────────────────┐  │
│  │ Type message   │  │
│  │          [Send]│  │
│  └────────────────┘  │
└──────────────────────┘
```

## 7. Tài liệu cần gửi team designer

Để team designer có thể bắt đầu làm việc ngay, tài liệu cần bao gồm:

1. ✅ **Tổng quan dự án** — Mục đích, đối tượng, công nghệ
2. ✅ **Sơ đồ luồng** — User flow + Admin flow (đã có trong research/02)
3. ✅ **Inventory các trang** — Danh sách routes, chức năng (đã có trong research/01)
4. ✅ **Chi tiết từng chức năng** — Chat, Admin, Auth (đã có trong research/01 + 02)
5. ✅ **Component hierarchy** — Cây component (đã có trong research/02)
6. ✅ **Data flow** — API endpoints, SSE events (đã có trong research/02)
7. ✅ **Đánh giá UX** — Điểm mạnh/yếu, so sánh (doc này)
8. ✅ **Đề xuất redesign** — Priority matrix, wireframe concept (doc này)
9. ⚠️ **Screenshots** — Chụp màn hình các trang hiện tại (cần làm thủ công)
10. ⚠️ **Brand guidelines** — Nếu có logo, màu sắc thương hiệu (cần từ stakeholder)
