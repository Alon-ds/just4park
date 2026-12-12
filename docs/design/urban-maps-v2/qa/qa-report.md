# Urban Maps V2 - QA report

Date: 2026-12-12  
Branch: `devloper`  
Commit at verification: `424b1d1`

## Scope

Implemented the mobile-first RTL shell and navigation changes from `implementation.md` while preserving the existing Search V2, Leaflet map, pricing, prediction, routing, marketplace, appeals and AWS service contracts.

The existing Leaflet/OpenStreetMap-compatible map renderer was retained. MapLibre was evaluated but not introduced because no approved provider/runtime migration was required; this avoids changing map infrastructure or credentials.

## Screenshots

- [Before desktop](./before-desktop.png)
- [Before mobile](./before-mobile.png)
- [After desktop](./after-desktop.png)
- [After mobile](./after-mobile.png)

Before images are the real baseline captures from the preceding Mobile First V1 audit. After images were captured against `http://127.0.0.1:5199/login` with Playwright at 1440x900 and 390x844.

## Implemented

- Deep-navy Urban Maps V2 tokens, white surfaces, compact controls, RTL-safe mobile spacing and safe-area bottom navigation.
- Mobile navigation for חיפוש חניה, ערעורים and פרופיל.
- Routines and Smart Assistant links removed from visible navigation; `/routines` and `/chat` redirect to search while their code/data remain intact.
- Routine suggestion polling and suggestion UI removed from SearchPage; normal search, map, routing and pricing paths remain unchanged.
- Google sign-up and demo-login buttons removed. Development email login remains available for local testing and existing accounts are preserved.
- Layout and search tests updated to assert the frozen-surface behavior.

## Verification

- Frontend unit tests: **40 files passed, 325 passed, 7 intentionally skipped** (legacy routine-suggestion tests for the frozen surface).
- ESLint: passed.
- TypeScript/Vite production build: passed; Vite emitted the existing chunk-size warning for the main bundle.
- `git diff --check`: passed.
- Real runtime HTTP check: `127.0.0.1:5199/login` returned 200.

## Blockers / follow-up

- A production-grade verified-email OTP or magic-link flow is not present in the existing User Service contract. The visible Google flow is removed, but production email ownership verification must be implemented by the auth owner before enabling production email-only authentication; no fake verification was added.
- The automated screenshot run is unauthenticated and therefore covers the login surface. Authenticated search/result/detail visual QA should be run with an approved test account/session; no real booking, appeal, email or paid AWS action was performed.
- Parallel Appeals files were preserved and not modified by this work.
