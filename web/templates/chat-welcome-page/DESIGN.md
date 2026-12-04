---
name: Vietnam Educational Law Intelligence System
colors:
  surface: '#f9f9ff'
  surface-dim: '#d3daea'
  surface-bright: '#f9f9ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f0f3ff'
  surface-container: '#e7eefe'
  surface-container-high: '#e2e8f8'
  surface-container-highest: '#dce2f3'
  on-surface: '#151c27'
  on-surface-variant: '#434654'
  inverse-surface: '#2a313d'
  inverse-on-surface: '#ebf1ff'
  outline: '#737686'
  outline-variant: '#c3c5d7'
  surface-tint: '#1353d8'
  primary: '#003fb1'
  on-primary: '#ffffff'
  primary-container: '#1a56db'
  on-primary-container: '#d4dcff'
  inverse-primary: '#b5c4ff'
  secondary: '#006c4a'
  on-secondary: '#ffffff'
  secondary-container: '#82f5c1'
  on-secondary-container: '#00714e'
  tertiary: '#852b00'
  on-tertiary: '#ffffff'
  tertiary-container: '#ad3b00'
  on-tertiary-container: '#ffd4c5'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#dbe1ff'
  primary-fixed-dim: '#b5c4ff'
  on-primary-fixed: '#00174d'
  on-primary-fixed-variant: '#003dab'
  secondary-fixed: '#85f8c4'
  secondary-fixed-dim: '#68dba9'
  on-secondary-fixed: '#002114'
  on-secondary-fixed-variant: '#005137'
  tertiary-fixed: '#ffdbcf'
  tertiary-fixed-dim: '#ffb59a'
  on-tertiary-fixed: '#380d00'
  on-tertiary-fixed-variant: '#802a00'
  background: '#f9f9ff'
  on-background: '#151c27'
  surface-variant: '#dce2f3'
typography:
  display-lg:
    fontFamily: Inter
    fontSize: 48px
    fontWeight: '700'
    lineHeight: 56px
    letterSpacing: -0.02em
  headline-xl:
    fontFamily: Inter
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
  headline-lg:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  body-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '400'
    lineHeight: 28px
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  legal-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 22px
  label-caps:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.05em
  headline-xl-mobile:
    fontFamily: Inter
    fontSize: 28px
    fontWeight: '600'
    lineHeight: 36px
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  container-max: 1280px
  gutter: 24px
  margin-mobile: 16px
  margin-desktop: 40px
  stack-sm: 8px
  stack-md: 16px
  stack-lg: 32px
  section-gap: 64px
---

## Brand & Style

This design system is engineered to bridge the gap between the rigid complexity of Vietnamese educational law and the intuitive speed of modern AI. The aesthetic direction is "Clear Authority"—a blend of professional legal standards with a forward-looking, 2026-inspired interface.

The brand personality is that of a "Senior Consultant": knowledgeable and precise, yet accessible and supportive. To achieve this, we utilize a **Glassmorphic** style which represents transparency in legal processes. The UI feels lightweight and breathable, using depth and soft blurs to organize complex information hierarchies without overwhelming the educator or administrator. 

The visual narrative focuses on "Organic Intelligence," where AI interactions aren't robotic but fluid, using soft glows and translucent layers to signify active thought and collaborative problem-solving.

## Colors

The palette is anchored by **Deep Educational Blue (#1A56DB)**, establishing a foundation of institutional trust and authority. This is contrasted with **Violet/Indigo**, which is reserved exclusively for AI-driven features, insights, and generative states.

**Secondary Soft Mint (#059669)** provides a calming corrective to the intensity of legal text, used for success states and highlighting positive compliance. 

The background utilizes a high-contrast strategy: a very clean base allows the **Glassy White** surfaces to pop. These glass surfaces must maintain high legibility; therefore, background blurs are heavy (20px+) to ensure that text contrast never dips below WCAG AA standards.

## Typography

This design system utilizes a unified typeface strategy featuring **Inter** across all typographic levels. By using a single, high-performance variable font, we ensure maximum functional clarity and technical reliability for complex Vietnamese diacritics while maintaining a sleek, modern legal aesthetic.

Hierarchy is established through weight and scale rather than typeface switching. Headlines use semi-bold and bold weights to project authority, while body text prioritizes a slightly larger line height (1.5x - 1.6x) to reduce cognitive load when reading dense legal documents. Labels and metadata use Inter with slightly tighter tracking to differentiate them from narrative legal advice. This clean, Swiss-inspired approach ensures the interface feels both innovative and impeccably organized.

## Layout & Spacing

This design system uses a **Fluid Grid** model with a 12-column structure for desktop. To maintain the "approachable" feel, we employ generous white space and wide gutters (24px).

1. **Desktop:** 12 columns, 40px margins. Content is primarily centered in a max-width container to prevent line-lengths of legal text from becoming unreadable.
2. **Tablet:** 8 columns, 24px margins. Sidebars transition to collapsible overlays or bottom sheets.
3. **Mobile:** 4 columns, 16px margins. Stacked layout with increased vertical padding for touch targets.

Spacing follows an 8px base unit, ensuring a consistent rhythmic scale across all components.

## Elevation & Depth

Hierarchy is established through **Backdrop Blurs** and **Ambient Shadows** rather than heavy borders.

- **Level 0 (Base):** Background surface.
- **Level 1 (Subtle):** Translucent sidebars (Blur: 16px, Opacity: 40%).
- **Level 2 (Active Cards):** Glass cards with a 1px white inner border (Opacity: 50%) and a very soft, diffused shadow (Blur: 30px, Y: 10, Color: Primary Blue at 5% opacity).
- **Level 3 (Modals/Overlays):** High-opacity glass (80%) with a deep shadow (Blur: 50px, Y: 20) and a subtle Indigo glow for AI-specific prompts.

The use of "Soft Glows" (box-shadow with a color tint) is reserved for active AI agents and primary call-to-action buttons to create a 2026-tech aesthetic.

## Shapes

The shape language is defined by "Soft Organicism." Following the requested **Rounded** corners (0.5rem base), we avoid sharp edges to maintain an approachable brand image.

- **Standard Cards/Modules:** Use `radius_lg` (1rem).
- **Major Containers/Main Chat Area:** Use `radius_xl` (1.5rem) to create a distinct, nested look.
- **Form Inputs & Small Buttons:** Use `radius_base` (0.5rem) to maintain functional density.
- **Pills/Tags:** Full rounded (capsule) shape for easy identification.

## Components

### Buttons
- **Primary:** Solid #1A56DB with a subtle Indigo glow transition on hover. Soft rounded corners (1rem).
- **AI Action:** Gradient background (Blue to Violet), high-blur shadow, and white text.
- **Ghost:** Transparent background with a 1px Blue/Violet border, becoming a glass card on hover.

### Glass Cards
- Used for legal summaries and AI responses. Features a 1px white border stroke at 20% opacity to "cut" the card out from the background. Background-blur: 24px.

### Input Fields
- Soft gray backgrounds that transition to a white glass state with a Blue/Violet border glow when focused. Labels always sit above the field for clarity.

### Translucent Sidebar
- A vertical navigation element using `blur: 32px` and `background: rgba(255,255,255,0.6)`. Active states are indicated by a thick vertical bar in Primary Blue and a subtle background tint.

### Status Indicators
- **AI Pulse:** A soft-glowing violet dot used when the agent is "thinking" or processing legal documents.
- **Transparency Chips:** Small, high-contrast pills indicating the source of a legal quote (e.g., "Decree 123/2024/ND-CP") using the Secondary Teal color.

### Long Legal Text Containers
- Specialized blocks with increased line height, "Inter" font, and indented paragraphs. Key terms are highlighted in a subtle Teal background with rounded corners (4px).