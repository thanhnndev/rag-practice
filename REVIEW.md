---
phase: code-review
reviewed: 2026-05-17T20:30:00Z
depth: standard
files_reviewed: 2
files_reviewed_list:
  - src/api/chat_router.py
  - web/app/(dashboard)/chat/MessageBubble.tsx
findings:
  critical: 0
  warning: 4
  info: 6
  total: 10
status: issues_found
---

# Code Review Report

**Reviewed:** 2026-05-17T20:30:00Z
**Depth:** standard
**Files Reviewed:** 2
**Status:** issues_found

## Summary

Reviewed two files: the backend SSE streaming router (`src/api/chat_router.py`) and the frontend message bubble component (`web/app/(dashboard)/chat/MessageBubble.tsx`). The backend changes add `normalize_citation()` normalization to three `done` event yield sites in the streaming path, addressing a gap where the sync endpoint had normalization but streaming didn't. The frontend adds interactive citation tooltips using `@base-ui/react` Popover.

Key findings: 4 warnings (including a real positioning bug caused by a shared ref), and 6 info items covering import consistency, accessibility, and code quality. No critical (security) issues found.

---

## Warnings

### WR-01: citationTriggerRef returns wrong element for popover positioning

**File:** `web/app/(dashboard)/chat/MessageBubble.tsx:211-215`
**Severity:** Warning

**Issue:**
`citationTriggerRef` is a single `useRef<HTMLButtonElement | null>` that gets **overwritten** by every rendered citation trigger. The ref callback on line 211-213 fires for every `<PopoverTrigger>` element during render — only the **last** rendered citation retains its reference. When the user clicks on *any* citation (line 214-216), `citationTriggerRef.current` points to the **last** citation element rendered, not the one that was clicked. This means:

1. `getBoundingClientRect()` returns the wrong element's position
2. The `spaceRight`/`spaceLeft` calculation uses irrelevant geometry
3. The popover can appear on the wrong side of the screen

**Fix:**
Use `event.currentTarget` from the click event instead of a shared ref. This correctly gets the element that was actually clicked.

```tsx
// Instead of:
onClick={() => {
  handleCitationOpen(text, citationTriggerRef.current);
}}

// Use:
onClick={(e) => {
  handleCitationOpen(text, e.currentTarget);
}}
```

This also makes the `citationTriggerRef` entirely unnecessary — it can be removed from the component.

---

### WR-02: Missing vertical overflow check in popover positioning

**File:** `web/app/(dashboard)/chat/MessageBubble.tsx:78-93`
**Severity:** Warning

**Issue:**
The `handleCitationOpen` function determines popover side (line 92) using only **horizontal** space (`spaceRight < 280`). It does not check whether there is sufficient **vertical** space above or below the trigger. If the citation is near the bottom of the viewport, `side="bottom"` could cause the popover to extend beyond the visible area.

While `@base-ui/react`'s floating UI may auto-flip, relying on it as the sole guard is fragile — the flip heuristic may not be optimal for your specific 280px threshold.

**Fix:**
Add vertical space detection alongside horizontal:

```tsx
const spaceBelow = window.innerHeight - rect.bottom;
const spaceAbove = rect.top;
const popoverHeight = 200; // approximate popover height

// Open upward if there's more vertical space above, or if below is insufficient
if (spaceBelow < popoverHeight && spaceAbove > spaceBelow) {
  setCitationSide("top");
} else if (spaceRight < 280 && spaceRight < spaceLeft) {
  setCitationSide("bottom");
} else {
  setCitationSide("top");
}
```

---

### WR-03: Local import `normalize_citation` loaded twice in the same call chain

**File:** `src/api/chat_router.py:90`
**Severity:** Warning

**Issue:**
`normalize_citation` is imported **twice** in the same execution path:
1. In `_stream_event_generator` (line 129) — lazy import alongside `check_prompt_injection` and `get_injection_warning`
2. In `_yield_direct_response` (line 90) — import of only `normalize_citation`

`_yield_direct_response` is only ever called from `_stream_event_generator` (line 149). By the time it executes, `normalize_citation` is already in scope from the lazy import at line 129. The import on line 90 adds unnecessary overhead (import resolution + `sys.modules` check) on every short-circuit routing path.

**Fix:**
Remove the redundant import from `_yield_direct_response`. `normalize_citation` is already available from the lazy import at line 129:

```python
# Remove these 2 lines (90-91):
from src.core.guardrails import normalize_citation
yield _sse_event({
    "done": True,
    "response": normalize_citation(response),
    ...

# Simply use normalize_citation directly — it's already imported at line 129
```

Note: The import on line 129 covers all of `_stream_event_generator`, and `_yield_direct_response` is a nested generator called within its scope, so the symbol is accessible.

---

### WR-04: `handleCitationOpen` recalculates position when closing (unnecessary work)

**File:** `web/app/(dashboard)/chat/MessageBubble.tsx:78-96`
**Severity:** Warning

**Issue:**
When clicking an already-open citation (toggle-close), `handleCitationOpen` still calls `getBoundingClientRect()` (line 86-93) and calls `setCitationSide()`, causing an unnecessary state update and re-render. The position is irrelevant when closing.

**Fix:**
Guard the position detection behind the toggle-close check:

```tsx
const handleCitationOpen = useCallback((text: string, triggerEl: HTMLButtonElement | null) => {
  const isClosing = text === activeCitation;

  if (activeCitation && activeCitation !== text) {
    setActiveCitation(null);
  }

  if (triggerEl && !isClosing) {
    const rect = triggerEl.getBoundingClientRect();
    const viewportWidth = window.innerWidth;
    const spaceRight = viewportWidth - rect.right;
    const spaceLeft = rect.left;
    setCitationSide(spaceRight < 280 && spaceRight < spaceLeft ? "bottom" : "top");
  }

  setActiveCitation(isClosing ? null : text);
}, [activeCitation]);
```

---

## Info

### IN-01: Comment describes isLeft/isRight but code uses top/bottom

**File:** `web/app/(dashboard)/chat/MessageBubble.tsx:90-92`
**Severity:** Info

**Issue:**
The comments on lines 90-92 describe positioning in terms of `isLeft`/`isRight`:
> "If citation is in the right half of viewport, popover opens to the left (isRight); if in the left half, opens to the top (isLeft)."

But the state variable is `citationSide` with values `"top"` | `"bottom"`, and no `isLeft`/`isRight` concept exists in the code. The comments don't match the implementation — the actual logic chooses between `top` and `bottom` sides, not left/right.

**Fix:**
Update the comment to accurately describe what the code does:

```typescript
// If there's less than 280px to the right AND less space on right than left,
// open below the trigger (to avoid horizontal overflow). Otherwise open above.
setCitationSide(spaceRight < 280 && spaceRight < spaceLeft ? "bottom" : "top");
```

---

### IN-02: Unnecessary `.cancel()` calls on already-completed tasks

**File:** `src/api/chat_router.py:227,229`
**Severity:** Info

**Issue:**
In the "both-completed" branch (line 223), `token_task.cancel()` (line 227) and `heartbeat_task.cancel()` (line 229) are called after `.result()` has already been obtained. For completed `asyncio.Task` objects, `.cancel()` is a no-op (returns `False`). These calls are misleading — they suggest the tasks might still be running when they've already completed.

**Fix:**
Remove the unnecessary cancel calls:

```python
if token_task in done and heartbeat_task in done:
    token_result = token_task.result()
    heartbeat_result = heartbeat_task.result()
    # No cancel needed — both tasks are already done
```

---

### IN-03: Missing ARIA attributes on citation popovers

**File:** `web/app/(dashboard)/chat/MessageBubble.tsx:210-253`
**Severity:** Info

**Issue:**
The citation popover lacks accessible ARIA attributes:

1. `PopoverTrigger` (the citation button, line 210-219) has no `aria-label` describing which citation it refers to
2. `PopoverContent` (line 221-253) has no `role` attribute — `role="tooltip"` would be appropriate for citation tooltips
3. No `aria-describedby` connects the trigger to the popover content

**Fix:**
Add appropriate ARIA attributes:

```tsx
<PopoverTrigger
  onClick={(e) => handleCitationOpen(text, e.currentTarget)}
  className="..."
  aria-label={`Xem thông tin trích dẫn: ${text}`}
>
  {children}
</PopoverTrigger>
<PopoverContent
  side={citationSide}
  align="center"
  sideOffset={6}
  className="w-64 p-0"
  role="tooltip"
>
```

---

### IN-04: TypeScript `any` in ReactMarkdown `code` component props

**File:** `web/app/(dashboard)/chat/MessageBubble.tsx:181`
**Severity:** Info

**Issue:**
The `code` component in ReactMarkdown uses `: any` for its props type:

```typescript
code: ({ inline, children, ...props }: any) =>
```

ReactMarkdown provides proper TypeScript types (e.g., `Components` from `react-markdown`). Using `any` defeats type safety and hides potential prop-type mismatches.

**Fix:**
Use proper types from ReactMarkdown:

```typescript
import type { Components } from "react-markdown";

// Then inside components:
code: ({ inline, children, ...props }: Parameters<NonNullable<Components["code"]>>[0]) => {
```

Or use the `ComponentPropsWithoutRef` pattern for cleaner typing.

---

### IN-05: Citation regex `[^\]]*` is greedy — potential false positives in edge cases

**File:** `web/app/(dashboard)/chat/MessageBubble.tsx:63`
**Severity:** Info

**Issue:**
The citation-matching regex `(\[\d+[^\]]*\],?\s*(?:Điều\s+\d+(?:[,\s]*Khoản\s+\d+)?)?)` uses `[^\]]*` which matches any characters except `]`. This means `[123, some random text]` would match, as would nested bracket-like structures. While this is intentional (citations contain Vietnamese text like "số hiệu"), it creates potential false positives when:

1. Non-citation bracket references (like markdown note markers) happen to start with a digit
2. Citation text is malformed or unexpected

Additionally, the regex requires bracket-delimited citations to start with `\d+` (digits). Non-numeric citation markers like `[Luật XYZ]` or `[Thông tư 123]` would NOT be wrapped in `**` by the replace, but `isCitationText` would still flag them as citations (line 71 matches legal keywords directly).

**Mitigation:**
Not necessarily actionable, but worth noting for future maintainers. If new citation formats emerge, both the replace regex (line 63) and `isCitationText` (lines 70-71) must be updated in tandem.

---

### IN-06: Redundant lazy import pattern across the file

**File:** `src/api/chat_router.py:90,129,377`
**Severity:** Info

**Issue:**
The `normalize_citation` function is imported 3 times across the file (lines 90, 129, 377) — once in three different functions. While each import is a cheap `sys.modules` lookup after the first call, this is inconsistent with how other modules (like `create_agent`) are imported:

- `create_agent` is imported only once (line 157)
- `check_prompt_injection` / `get_injection_warning` are imported twice (lines 129, 377)
- `normalize_citation` is imported three times (lines 90, 129, 377)

Consider a top-level lazy import pattern with a module-level `_lazy_guardrails` function, or simply import at the top of the file if these are always needed on any request path.

---

_Reviewed: 2026-05-17T20:30:00Z_
_Reviewer: OpenCode (gsd-code-reviewer)_
_Depth: standard_
