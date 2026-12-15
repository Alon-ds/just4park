# just4park V4.1: desktop UI refinement, QA report (2026-12-13)

Branch `devloper`. No push, merge, deploy, or backend or infrastructure change.
Note: an external process auto-committed the changes during the session (commits 3565318, 396c2ff, da4f815 and others under the owner's name).

## What changed
| Area | Change | File |
|---|---|---|
| Header | Logo `just4park` with a blue "4", an underline for the active page, a profile menu (email, profile, logout) in place of the email. Mobile is unchanged. | `components/Layout.tsx`, `desktop.css` |
| Layout | Top band: search panel (34%) and full-height map (66%). Below, full width: public lots in a row, then private parking in one compact row. | `desktop.css` |
| Search | Origin is a compact segmented control. "בחר יעד במפה", swap and "חשב זמן הגעה" are small text buttons. Departure and arrival sit side by side. Working radius slider. A single "מצא חניה" CTA. "איפוס סינונים" is removed from the desktop form (still available on mobile). | `SearchPage.tsx`, `he.ts`, `desktop.css` |
| Routing provider | The name "Amazon" is no longer shown. The duration still says "including traffic". | `ArrivalTimeField.tsx` |
| Legend | Floats on the map. "לא ידוע" and "סגור" are separate entries. | `SearchPage.tsx`, `he.ts` |
| Lot card | Name, rank and a short price (`24 ₪` / `כ־24 ₪ · פנגו` / `מחיר לא ידוע`). Availability rail "מצב נוכחי ← תחזית לשעת ההגעה" with tier colours. Driving and walking times with icons. "נווט לחניון" is the primary action. The full price wording stays for screen readers. | `RecommendedLotCard.tsx`, `parkingPresentation.ts` |

## Checks
- TypeScript (`tsc --noEmit`): passes.
- Vitest, components and lib: 223/223 passed. `RecommendedLotCard` 38/38, `Layout` 4/4.
- Full Vitest run: 313 passed, 12 failed, 7 skipped.
  - One failure is pre-existing and unrelated to the change: `SearchPage.test.tsx:304` calls `ready()`/`click()`, which are undefined. The same errors also break `npm run build`, which type-checks the tests.
  - The other failures are in `client`, `auth` and `appeals` draft tests. Those files were not changed. They were not re-run in isolation because the machine was overloaded with parallel processes, so whether they are flaky is **unverified**.
- E2E: not run. Two specs were updated to match the brief:
  - `journeys.spec.ts`: logout now goes through the profile menu.
  - `offline-journeys.spec.ts`: asserts the routing provider is **not** shown.
- Live check: a real search against the backend on RDS returned 3 public lots and 5 private ones, and the map tiles loaded. Screenshots are in `after/`.
- Mobile 390: the header was duplicated by the new menu. Fixed (menu hidden below 768px). A new screenshot has **not** been taken after the fix.

## Open issues (not fixed, outside visual scope)
1. `SearchPage.tsx` (`applyEtaResult`): an automatic ETA refresh that returns a different arrival time clears results that were just shown. In "depart now" mode this happens intermittently; the results disappear after a search.
2. There is no "כמעט מלא" category in the backend, so it is not shown.
3. The broken `SearchPage.test.tsx` blocks `npm run build`.
4. The ranking places an "unknown" lot (פיפו) third, ahead of nothing. The ranking policy for unknown availability needs checking separately.
