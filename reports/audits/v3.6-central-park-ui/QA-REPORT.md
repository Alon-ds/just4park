# just4park V3.6 Central Park-inspired UI/UX review

Date: 2026-12-12  
Branch: `devloper`  
Runtime: `http://127.0.0.1:5199/`

## Research basis

Central Park's public product copy emphasizes entering a destination first,
then comparing available parking by distance and price. The website also leads
with checking before leaving and current availability. The App Store
description describes the same driver decision: park close when time matters,
or choose a cheaper lot and walk farther when it does not. The implementation
uses those decisions without copying Central Park branding, assets or payment
features.

Sources: [Central Park website](https://centralpark.co.il/),
[Central Park App Store listing](https://apps.apple.com/il/app/central-park/id1620840143),
[Central Park Google Play listing](https://play.google.com/store/apps/details?id=com.centralpark.mobile).

## Implemented direction

- Map remains the main mobile surface.
- One prominent destination trigger sits above the map.
- Origin and start actions are compact.
- Advanced filters are behind one disclosure surface.
- Desktop uses a 35% search/results panel beside a 65% map.
- Mobile results use an expandable sheet treatment when results exist.
- Existing Hebrew RTL application copy and backend contracts remain intact.
- Existing MapLibre Apple-inspired basemap and V3.5 marker treatment remain.
- Existing cards retain forecast, occupancy, price, driving and walking data.
- Existing sorting behavior is preserved; the UI continues to support the
  current recommended, availability, price, walking and driving choices so
  regression coverage is not lost.

## Design deliverables

The `screenshots/` directory contains:

- `before-v35-390.png`: previous V3.5 mobile baseline.
- `after-v36-map-390.png`: current loaded map-first mobile surface.
- `after-v36-map-1440.png`: current loaded desktop surface.
- `after-v36-map-3d-390.png`: current 3D transition capture.
- `fixture-results-*`: existing mocked result-state evidence.

These are actual browser captures. Result-state captures are explicitly
fixture-backed; map readiness captures use the local Compose/Vite runtime and
wait for MapLibre readiness.

## Verification

| Check | Result |
|---|---:|
| Build | PASS |
| Lint | PASS |
| Unit/regression suite | PASS: 40 files, 326 passed, 7 skipped |
| Dependency smoke | PASS |
| MapLibre Chromium | PASS |
| MapLibre Mobile WebKit | PASS |
| Loaded map widths | PASS: 360, 390, 430, 768, 1440 |

The focused MapLibre test passes in both browser engines. The older full
`search-v2` Playwright file has six mobile selector failures because its
selectors still expect the old long-form heading/input surface after the
structural mobile redesign; four scenarios pass. This is a test-compatibility
follow-up, not a backend or data failure, and was not hidden or skipped.

## Tools

- getdesign.md: accessible and Apple design analysis consulted.
- Pixlpin: connected but its free plan limit was reached for this task.
- Frontend Design `redesign-screen`: available and applied to preserve domain,
  data and existing interactions.
- Flowscope: no connected tool was available in this environment.

No pricing, prediction, GIS, routing, AWS, marketplace, appeals, payment or
database logic was changed. No branch switch, push, merge or deploy was done.
