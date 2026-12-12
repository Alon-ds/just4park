# just4park V3.2 QA report

Date: 2026-12-12  
Branch: `devloper`  
Runtime: `http://127.0.0.1:5199/`  

## Outcome

The frontend now starts with a dependency self-check and repairs the named
frontend volume with `npm ci` when the lockfile changes or MapLibre assets are
missing. The active map renderer is MapLibre GL JS with an OpenFreeMap Positron
style URL by default, while Leaflet remains the fallback when the style URL is
not configured.

The MapLibre renderer includes price/status markers, selected-marker camera
movement, map/list click synchronization through the existing callbacks,
geolocation/recenter controls, compass/navigation controls, a 2D/3D toggle,
route GeoJSON support, and runtime layer overrides for a restrained monochrome
visual hierarchy. The custom style contract is stored at
`frontend/src/map/just4park-map-style.json`.

## Test evidence

| Check | Result | Evidence |
|---|---:|---|
| Frontend build | PASS | `npm run build` exit 0 |
| Frontend lint | PASS | `npm run lint` exit 0 |
| Frontend unit/regression suite | PASS | 40 files, 325 passed, 7 skipped |
| Dependency smoke test | PASS | MapLibre 5.24.1, CSS/JS present, lock marker matches |
| MapLibre Chromium | PASS | 2D/3D toggle and active renderer |
| MapLibre Mobile WebKit | PASS | 2D/3D toggle and active renderer |
| Responsive screenshots | CAPTURED | 360, 390, 430, 768, 1440 px |

The existing seven skipped tests were not removed or weakened. The build emits
the existing chunk-size warning for the main bundle; it is non-failing.

## Fixtures versus live backend

The `search-v2` result-state screenshots use mocked Playwright API fixtures.
They validate status, forecast, pricing, cards, comparison and RTL behavior,
but are not evidence of live parking inventory.

The MapLibre renderer screenshots and browser checks run against the live local
Vite/Compose runtime on port 5199. The active renderer and vector base style
are real runtime behavior. The empty-map renderer check intentionally does not
fabricate parking results.

No live backend search result, price, route, or availability value was
invented or substituted for a fixture. Existing algorithms and backend
services were not changed.

## Design review tools

- `getdesign.md`: accessible; the repository `DESIGN.md` direction was used.
- Pixlpin: accessible; map/list locator and mobile navigation references were
  used for hierarchy and bottom-sheet/card decisions.
- Frontend Design / redesign-screen skill: accessible and applied to the
  mobile-first visual review.
- Playwright: accessible and used for Chromium and Mobile WebKit validation.
- Maputnik, Flowscope and CUA: not required for this implementation and not
  used.

## Map provider evaluation

Amazon Location Maps was evaluated for MapLibre compatibility, Monochrome
style support, Israel coverage, Hebrew labeling considerations and request
pricing. No paid AWS map service was enabled. The runtime default is the
OpenFreeMap Positron-compatible style URL, and the renderer retains a Leaflet
fallback. Switching to Amazon Location remains an opt-in configuration change
requiring owner approval and credential/cost validation.

References: [Amazon Location Maps](https://docs.aws.amazon.com/location/latest/developerguide/maps.html),
[map styles](https://docs.aws.amazon.com/location/latest/developerguide/map-styles.html),
[data quality and coverage](https://docs.aws.amazon.com/location/latest/developerguide/data-quality.html),
[pricing](https://aws.amazon.com/location/pricing/).

## Visual QA notes

The responsive captures cover the requested widths. The mobile layout keeps
the map prominent, uses compact controls, and leaves detailed parking data in
the existing result/card flow. Desktop retains the split search/map workspace.
The marker component uses the same public price/status inputs as cards; unknown
prices remain unknown and missing forecasts are not converted to occupancy
claims.

## Recovery changes

- Added startup dependency synchronization in the frontend container.
- Added `deps:smoke` for lockfile/package/asset verification.
- Documented recovery without deleting Compose volumes.
- Rebuilt only the frontend image/container; database and persistent volumes
  were preserved.

No push, merge, deploy, branch change, AWS mutation, or paid map provisioning
was performed.
