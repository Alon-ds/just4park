# just4park V3.4 Apple-inspired map QA

Date: 2026-12-12  
Branch: `devloper`  
Runtime: `http://127.0.0.1:5199/`

## Result

The previous monochrome/Positron direction was replaced with a dedicated
Apple-inspired Bright vector style at
`frontend/src/map/just4park-apple-inspired.json`.

The final style uses warm off-white land, white roads, warm-gray buildings,
pastel green parks, soft blue water, reduced POI labels, English geographic
labels, and a real building extrusion layer where building height data is
available. The application shell, search controls and parking information stay
Hebrew RTL.

## P0 language investigation

The downloaded Liberty and Bright style specifications were inspected. Their
street-name layers use `source-layer: transportation_name`; the old style
expression preferred `name:nonlatin` before `name_en`, which allowed reversed
Hebrew labels to appear. The custom style rewrites every text-field expression
to `name:en`, then `name_en`, then `name_latin`, with no Hebrew `name` fallback.
The POI and aerodrome label layers are hidden or reduced in the custom style.

The style is loaded as a local MapLibre `StyleSpecification`, not merely
described in code. Liberty and Bright remain available only through an
explicit `?mapStyle=liberty` or `?mapStyle=bright` preview query for QA.

## Real rendered comparisons

The following screenshots were rendered in the browser after waiting for
MapLibre `load`/`idle` readiness:

- `liberty-390.png`: OpenFreeMap Liberty preview.
- `bright-390.png`: OpenFreeMap Bright preview.
- `final-390.png`: local just4park Apple-inspired style.
- `final-2d-*.png`: final style at 360, 390, 430, 768 and 1440 pixels.
- `final-3d-390.png`: final style after the real 3D control transition.

The captures show actual vector streets, coast/water, buildings and English
geographic labels. No empty canvas was accepted.

## Interaction verification

- MapLibre renderer active.
- Vector style, sprite, glyph and tile requests load successfully.
- Smooth pan/zoom and mobile pinch behavior remain MapLibre-native.
- Compass/navigation and geolocation controls remain available.
- Recenter is explicit and manual exploration does not force recentering.
- 2D/3D camera transition remains active.
- Existing origin, destination and pending manual pins remain wired.
- Parking markers still use backend coordinates and public price formatting.
- Driving route remains solid blue; walking geometry remains a separate route.
- Leaflet remains the fallback when `VITE_MAPLIBRE_STYLE_URL=disabled`.

## Test evidence

| Check | Result |
|---|---:|
| `npm run build` | PASS |
| `npm run lint` | PASS |
| `npm run deps:smoke` | PASS, MapLibre 5.24.1 and lock marker match |
| Frontend suite | PASS, 40 files, 325 passed, 7 skipped |
| Chromium | PASS, loaded style/readiness and 2D/3D |
| Mobile WebKit | PASS, loaded style/readiness and 2D/3D |
| Responsive rendered maps | PASS, 360/390/430/768/1440 |

Fixture distinction: the renderer captures use mocked auth and saved-location
responses so the test does not invent parking inventory. Parking result and
pricing assertions in the existing suite use labeled fixtures. No pricing,
prediction, routing, GIS or AWS integration was changed.

## Tools used

- `getdesign.md`: accessible; Apple design analysis informed restrained chrome
  and warm neutral surfaces without copying its brand identity.
- Pixlpin: accessible; Apple Maps map/bottom-sheet screens were reviewed.
- Frontend Design `redesign-screen` skill: applied to preserve product data and
  interactions while changing visual structure.
- Maputnik: not available as a connected tool or executable in this session.

No paid map provider was enabled. No branch switch, push, merge, deployment,
AWS infrastructure change or data deletion was performed.
