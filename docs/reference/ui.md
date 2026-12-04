# Legal AI: UI/UX Guidelines

## 🎨 Design Philosophy
- **Trust & Authority**: Using deep colors and formal typography to evoke the feeling of a legal institution.
- **Glassmorphism 2.0**: Utilizing background blurs and subtle borders to create a layered, modern "Law Tech" aesthetic.
- **Micro-interactions**: Every click and action should have visual feedback (150-300ms transitions).

## 💎 Design Tokens
### Color Palette (Professional Blue)
- **Primary**: `#3b82f6` (Blue-500)
- **Background**: `#020617` (Slate-950)
- **Sidebar**: `#0f172a` (Slate-900)
- **Text**: `#f8fafc` (Slate-50)
- **Success**: `#22c55e` (Green-600)

### Typography
- **Headings**: `EB Garamond` (Serif, formal, authoritative).
- **Body**: `Lato` (Sans-serif, clean, professional).

## 🧩 Components
- **Message Bubbles**:
    - **User**: Right-aligned, Solid Blue.
    - **Assistant**: Left-aligned, Translucent Glass.
- **User Pill**: Sidebar element containing Avatar + Email + Role.
- **Source Cards**: Specialized blocks at the bottom of AI responses for citations.

## 🚫 Anti-patterns (Do not use)
- **No Emojis**: Emojis make the legal advisor look unprofessional. Always use **SVG Icons**.
- **No Purple/Pink**: These colors are associated with generic AI; we use Deep Blue to signify Legal Trust.
- **No High Opacity on Glass**: Keep background blurs readable but distinct.
