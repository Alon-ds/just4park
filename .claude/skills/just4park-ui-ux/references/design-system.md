# Design System Reference

Source of truth: `docs/product/ui-ux/tokens.json` (remote: `origin/docs/product-ui-ux`).
Current implementation: `frontend/src/index.css`.

## Approved palette

| Token | Value | Usage |
|---|---|---|
| `--primary` | `#0F766E` | Primary actions, links, active nav |
| `--primary-hover` | `#115E59` | Button hover |
| `--primary-soft` | `#E6F5F2` | Active nav bg, suggestion bg, focus ring fill |
| `--bg` | `#F5F7F8` | Page background |
| `--card` | `#FFFFFF` | Card and input surface |
| `--text` | `#17232D` | Body text |
| `--muted` | `#526372` | Secondary text, labels |
| `--border` | `#D7E0E5` | Input and card borders |
| `--red` / `--red-soft` | `#B91C1C` / `#FEE2E2` | Errors, destructive |
| `--yellow` / `--yellow-soft` | `#92400E` / `#FEF3C7` | Warnings, stale data |
| `--green` / `--green-soft` | `#166534` / `#DCFCE7` | Success, available |
| `--grey` / `--grey-soft` | `#475569` / `#E2E8F0` | Unknown, closed, secondary |

## Typography scale

| Token | Value | Usage |
|---|---|---|
| `--text-page` | `1.75rem` (28px desktop, 24px mobile) | Page headings (`h1`) |
| `--text-section` | `1.25rem` (20px) | Section headings (`h2`) |
| `--text-card` | `1.125rem` (18px) | Card headings (`h3`), prices |
| `--text-body` | `1rem` (16px) | Body text |
| `--text-label` | `0.875rem` (14px) | Labels, buttons, metadata |
| `--text-caption` | `0.8125rem` (13px) | Captions, badges |

Minimum font size: 13px. Numeric values use `font-variant-numeric: tabular-nums`.

## Spacing

Base unit: 4px. Common values: 8, 12, 16, 24, 32px.
Minimum touch target: **44px** height for all interactive elements.

## Radius tokens

| Token | Value |
|---|---|
| `--radius-control` | `10px` |
| `--radius-card` | `16px` |
| `--radius-dialog` | `20px` |

## Layout

- Document direction: `rtl`. Use logical CSS properties (`inset-inline-start`, etc).
- Use `dir="ltr"` only for: email addresses, coordinates, timestamps, ILS amounts.
- Max page width: `1280px`, centered.
- Search layout: right panel (form) `300–380px`, left column (map/results) fills.
- Mobile breakpoint: `767px` → single column, full-width buttons (except booking actions).
- Narrow edge case: `319px` → reduced padding, smaller card radius.

## Status badges

| Status | Class | Color |
|---|---|---|
| Available / \u05e4\u05e0\u05d5\u05d9 | `.status-AVAILABLE` | `--green` |
| Limited / \u05de\u05e7\u05d5\u05de\u05d5\u05ea \u05de\u05e2\u05d8\u05d9\u05dd | `.status-LIMITED` | `--yellow` |
| Full / \u05de\u05dc\u05d0 | `.status-FULL` | `--red` |
| Closed / Unknown | `.status-CLOSED`, `.status-UNKNOWN` | `--grey` |
| Private listing | `.badge.private` | `--blue` |
| Sample data | `.badge.sample` | `--grey` |

Never rely on color alone — always pair with text.

## Accessibility

- WCAG 2.2 AA target.
- Contrast ratio: 4.5:1 for normal text.
- Visible keyboard focus ring: `3px solid var(--focus)` with `2px offset`.
- Dialogs must trap focus and restore on close.
- Status changes: `role="alert"` or `aria-live="polite"`.
- Reduced motion: `@media (prefers-reduced-motion: reduce)`.
- No horizontal scroll at 320px width.
