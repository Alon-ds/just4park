# Quality Scoring Rubric

Maximum: 100 points. Target: ≥90 with no unresolved critical defects.
Untested criteria receive 0 verification credit.
A failing acceptance test cannot be overridden by a high score.

## Categories

| Category | Max | Description |
|---|---:|---|
| Functional correctness | 25 | Every button/input/interaction does what the spec says. API calls match contracts. No fabricated data. All states handled (loading/success/error/empty/partial). |
| Visual quality | 15 | Matches design-system.md tokens: teal primary, correct typography scale, spacing, card anatomy, RTL layout, status colors, no blue remnants. |
| User experience | 15 | Clear task flow, one primary action per section, helpful empty/error states, logical tab order, no dead ends, no confusing labels. |
| Responsive design | 10 | Works at 1440px, 768px, 390px, 320px. No horizontal scroll at 320px. Touch targets ≥44px. |
| Accessibility | 10 | Keyboard navigable, focus visible, screen reader labels, contrast 4.5:1, aria-live for dynamic content, semantic HTML. |
| Error handling | 10 | Invalid input shows inline message. API failures show actionable error. Stale data flagged. Partial failures preserved and explained. |
| Data integrity and privacy | 10 | No invented prices/availability/ETAs. Unknown stays unknown (not zero). Timezone correct (Asia/Jerusalem). No location tracking without consent. |
| Maintainability | 5 | Reuses existing components. No duplicate logic. TypeScript types correct. Consistent patterns with codebase. |

## Scoring guidance

**25 points (Functional correctness):**
- 25: All interactions work, all API contracts correct, all states handled.
- 20–24: One minor interaction gap or one state not handled.
- 15–19: Multiple gaps or one significant interaction broken.
- 0–14: Core functionality missing or broken.

**15 points (Visual quality):**
- 15: Matches spec precisely. Teal primary, correct typography, RTL, status colors correct.
- 10–14: Minor misalignments, one token deviation, or small spacing issues.
- 5–9: Blue remnants, wrong typography scale, broken RTL.
- 0–4: Does not match design system.

**10 points (Responsive design):**
- 10: All four breakpoints verified, no overflow.
- 7–9: Three breakpoints pass, one has minor issues.
- 4–6: Mobile layout broken or horizontal scroll at 320px.
- 0–3: Single-width design, mobile unusable.

## Deduction format

Each deduction must include:
- Category and point value.
- Evidence (what was observed, what was expected).
- Proposed correction.

Example:
> **Visual quality: -3 pts.** Primary button uses `#1D4ED8` (blue). Expected `#0F766E` (teal). Fix: replace `background: var(--blue)` with `background: var(--primary)` in `.btn`.
