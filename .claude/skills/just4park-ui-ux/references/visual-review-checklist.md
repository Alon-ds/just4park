# Visual Review Checklist

Run in Loop 4 for every major screen. Compare against design-system.md and spec SVGs.

## Color and typography
- [ ] Primary color is teal `#0F766E`, not blue `#1D4ED8`.
- [ ] All button/link/active states use `--primary` family.
- [ ] Page heading `h1` uses `--text-page` (28px desktop, 24px mobile).
- [ ] Section `h2` uses `--text-section` (20px).
- [ ] Card heading `h3` uses `--text-card` (18px).
- [ ] Labels, buttons: `--text-label` (14px).
- [ ] Captions, badges: `--text-caption` (13px).
- [ ] No text below 13px.
- [ ] Numeric values (prices, times, meters) use `tabular-nums`.

## Layout
- [ ] Document direction: RTL. Hebrew text flows right-to-left.
- [ ] `dir="ltr"` applied only to: email, coordinates, timestamps, amounts.
- [ ] Desktop: form panel right (~360px), map/results fills left column.
- [ ] Mobile (≤767px): single column, form first, then map/results.
- [ ] No horizontal scroll at 320px width.
- [ ] All interactive elements ≥44px height (touch target).
- [ ] Card padding: 16px/20px; section gap: 24px/32px.

## Status and states
- [ ] Available lots: green badge; Limited: amber; Full: red; Unknown: grey.
- [ ] Status conveyed by both color AND text, not color alone.
- [ ] Stale data: amber warning bar visible above card/section.
- [ ] Loading states: spinner shown, primary action disabled.
- [ ] Empty states: descriptive message, not blank space.
- [ ] Error states: red inline message with `role="alert"`.
- [ ] Success states: clear confirmation without fabricated data.

## Cards
- [ ] All cards share same anatomy: title, status, key metrics, details, actions.
- [ ] `RecommendedLotCard`: teal left border (3px `--primary`).
- [ ] Card `selected` state: `outline: 3px solid var(--primary)`.
- [ ] Actions row uses `booking-actions` flex with `gap: .5rem`.

## Forms
- [ ] All inputs have visible `<label>` elements (not placeholder-only).
- [ ] `input:focus` shows teal border + soft ring.
- [ ] Invalid inputs: `aria-invalid="true"` and red border.
- [ ] Radius field: slider + number input vertically stacked.
- [ ] OriginSelector: GPS/manual/clear buttons visible in `.origin-actions`.
- [ ] Address suggestions dropdown: `.address-suggestions` with correct z-index and shadow.

## Responsive spot-checks
- [ ] 1440×900: full two-column search layout.
- [ ] 768×1024: form above map, full-width buttons.
- [ ] 390×844: single column, all content accessible.
- [ ] 320px: no overflow, reduced padding, text readable.
