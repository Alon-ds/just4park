# just4park V3.3 Premium Map QA

Date: 2026-12-12  
Branch: `devloper`  
Runtime: `http://127.0.0.1:5199/`

## P0 map-rendering investigation

The empty mobile screenshots were not caused by missing MapLibre assets. A
read-only browser diagnostic at 390px found:

- MapLibre CSS and JS: HTTP 200.
- Vector style: HTTP 200.
- Vector planet tile requests: HTTP 200.
- Sprite JSON and PNG: HTTP 200.
- Glyph PBF requests: HTTP 200.
- Canvas: 364 by 412 pixels inside a 366 by 414 pixel map container.
- Browser errors: none.
- Browser warnings: GPU stall warnings and nullable style values only.

The confirmed failure was screenshot timing: the test captured after the canvas
was created but before MapLibre reached its ready/idle state. The renderer now
publishes bounded diagnostic attributes (`data-map-ready`, `data-map-error`,
`data-map-style`) and calls `resize()` through a `ResizeObserver`. Playwright
waits for `data-map-ready="ready"` and the applied style contract before
capturing. Empty or partially loaded maps are rejected by the test.

## Implemented

- Runtime-applied `just4park-map-style.json` contract for building, park, water,
  road and background overrides.
- Reduced POI noise and preserved vector street/building rendering.
- Hebrew-first locale remains configured; the provider's available label data
  is respected rather than fabricated.
- Destination, origin and pending manual-selection pins now render in MapLibre.
- 2D/3D, compass, recenter, geolocation, drag/pan, pinch zoom and map click
  controls remain available.
- Desktop workspace now uses an explicit approximately 35% search/results
  panel and 65% map split.
- Mobile map sizing is viewport-based and the map remains the first surface.
- Mobile now has a floating destination trigger/search surface, compact origin
  action, primary start action and a separate advanced-filter sheet; the long
  desktop form is not rendered into the mobile visual flow.
- Route lines and parking marker state continue using existing backend values.

## Evidence

| Check | Result |
|---|---:|
| `npm run build` | PASS |
| `npm run lint` | PASS |
| `npm test -- --run` | PASS: 40 files, 325 passed, 7 skipped |
| `npm run deps:smoke` | PASS |
| MapLibre Chromium | PASS: 1 test |
| MapLibre Mobile WebKit | PASS: 1 test |
| Actual vector map readiness | PASS: style, tiles, glyphs and sprites loaded |
| Requested widths | Captured at 360, 390, 430, 768 and 1440 |

## Fixture and live distinction

The active MapLibre screenshots are captured against the local Compose/Vite
runtime on port 5199 and contain a real loaded vector map. The renderer test
uses mocked auth and saved-location responses only; it intentionally does not
fabricate parking results. Existing parking-result screenshots and unit tests
that use mocked lots remain fixtures and are labeled as such in the V3.2 QA
archive. No live parking price, route, coordinate or availability value was
invented.

A separate live-backend search result could not be claimed from this renderer
test because no authenticated live search contract was invoked. Backend and
database data were left untouched.

## Design references actually accessible

- `getdesign.md`: accessible. Apple-style analysis was consulted for restrained
  chrome, white-space discipline and compact circular utility controls; its
  visual identity was not copied.
- Pixlpin: accessible. Apple Maps and Bolt map screens were reviewed for the
  map-first search field, marker layer and expandable result sheet pattern.
- Frontend Design `redesign-screen` skill: read and applied to preserve domain,
  data and existing interactions while changing structure.
- Maputnik: not available as an executable or connected tool in this session.
- Playwright: accessible and used for Chromium and Mobile WebKit.

## Constraints respected

No branch switch, push, merge, deploy, AWS infrastructure change, paid map
provider enablement, data deletion, prediction change or pricing algorithm
change was performed. Existing seven skipped tests were preserved.
