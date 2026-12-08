# Accessibility Checklist

WCAG 2.2 AA target. Run in Loop 4.

## Keyboard navigation
- [ ] All interactive elements reachable by Tab key.
- [ ] Tab order follows visual/reading order (RTL: right-to-left for Hebrew, top-to-bottom).
- [ ] Dropdown suggestions: arrow keys move focus, Enter selects, Escape closes.
- [ ] Modal/dialog: focus trapped inside; on close, focus returns to trigger element.
- [ ] No keyboard focus traps on non-modal elements.

## Focus indicators
- [ ] All focused elements show visible ring: `3px solid var(--focus)` with 2px offset.
- [ ] Focus ring not hidden by `outline: none` without replacement.
- [ ] `:focus-visible` used (not `:focus`) to avoid showing ring on mouse click.

## Screen reader support
- [ ] All form inputs have associated `<label>` or `aria-label`.
- [ ] Error messages use `role="alert"` or `aria-live="assertive"`.
- [ ] Status updates use `aria-live="polite"` (loading, search results count).
- [ ] Icons without adjacent text have `aria-label` or `aria-hidden="true"`.
- [ ] Buttons have descriptive accessible names (not just icons).
- [ ] Map: non-map selection path available; map not required.

## Color and contrast
- [ ] Normal text (≤18px): contrast ratio ≥ 4.5:1.
- [ ] Large text (≥18px bold or ≥24px): contrast ratio ≥ 3:1.
- [ ] Interactive element boundaries: contrast ≥ 3:1 against adjacent colors.
- [ ] Status communicated by text + icon, not color alone.

## Reduced motion
- [ ] `@media (prefers-reduced-motion: reduce)` applied to spinner animation.
- [ ] No auto-playing animations that run >5 seconds.

## Semantic structure
- [ ] One `<h1>` per page. Section headings use `<h2>`, card headings `<h3>`.
- [ ] `<nav>` landmark wraps navigation links.
- [ ] `<main>` landmark wraps page content.
- [ ] Lists use `<ul>`/`<ol>` with `<li>` (not `<div>` sequences).
- [ ] `<dl>/<dt>/<dd>` for fact pairs (address, times, price in lot cards).
- [ ] `<article>` for self-contained cards (RecommendedLotCard, ListingCard).
- [ ] `<section>` with accessible name for result groups.

## Forms
- [ ] `required` attribute on required fields.
- [ ] `aria-invalid="true"` set when field has error.
- [ ] Error message linked to input via `aria-describedby`.
- [ ] No information conveyed only through placeholder text.
