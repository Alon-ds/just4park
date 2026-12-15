# just4park V3.5 Clean Apple Maps Style QA

Date: 2026-12-12  
Branch: `devloper`  
Runtime: `http://127.0.0.1:5199/`

## Changes

- Replaced text-bearing parking markers with SVG water-drop pins.
- Removed prices, names, `P`, and all visible marker text.
- Added a small white center dot, white outline and subtle shadow.
- Selected markers grow while retaining availability color.
- Unified MapLibre and Leaflet marker palette:
  - available `#25965D`
  - limited `#E8B53C`
  - full `#D94C4C`
  - unknown `#929AA4`
  - closed `#4B5563`
  - private remains blue
- Preserved accessible marker names through `aria-label`.
- Updated the local Apple-inspired style to land `#F5F4F0`, roads `#FFFFFF`,
  buildings `#E3E1DD`, parks `#E4E9DF`, water `#C6DFED`, labels `#697480` and
  MapLibre route blue `#007AFF`.
- Walking routes are dotted; navigation routes remain blue.
- Hebrew remains in application controls and parking information; geographic
  basemap labels remain English-only.

## Verification

| Check | Result |
|---|---:|
| Build | PASS |
| Lint | PASS |
| Frontend regression suite | PASS: 40 files, 325 passed, 7 skipped |
| Dependency smoke | PASS |
| Chromium MapLibre | PASS |
| Mobile WebKit MapLibre | PASS |
| Fully loaded map screenshots | PASS: 360, 390, 430, 768, 1440 |
| 2D/3D control | PASS |
| English-only basemap style | PASS by style expression inspection and rendered previews |

The existing tests and backend contracts were preserved. Pricing and prediction
logic were not changed. Marker labels remain accessible but no visible marker
contains pricing or parking-name text.

## Design tools

`getdesign.md` was accessible and its Apple design analysis was consulted for
restrained chrome and neutral surfaces. Pixlpin was attempted for an Apple Maps
marker reference, but the connected plan returned: “Free limit reached. Upgrade
for more.” The Frontend Design redesign skill was available and applied.
Maputnik was not available as a connected tool or executable.

No paid provider, AWS resource, backend, database, prediction, pricing or route
algorithm was changed. No branch switch, push, merge or deploy was performed.
