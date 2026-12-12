# just4park V3 Map Redesign QA

Date: 2026-12-12
Branch: `devloper`

## Implemented

- Added MapLibre GL JS as an opt-in vector renderer.
- Added AWS-style map URL configuration through `VITE_MAPLIBRE_STYLE_URL`.
- Added `frontend/src/map/just4park-map-style.json` as the custom style contract for the Amazon Location Monochrome base.
- Added premium price-marker DOM overlays, selected-marker state, route GeoJSON rendering, smooth camera movement and navigation controls.
- Preserved Leaflet as the default fallback when no verified MapLibre style URL is configured.
- Preserved marker selection, manual map clicks, existing coordinates, route geometry and all parking data paths.

## AWS evaluation

AWS documentation confirms Amazon Location dynamic maps use MapLibre, support Monochrome styles, support Israel map coverage and allow map label language configuration. Amazon Location is request-priced beyond the free tier. No AWS resource, key, map resource or paid service was created.

Runtime verification was intentionally limited because this checkout has no `VITE_MAPLIBRE_STYLE_URL` or Amazon Location auth configured. Therefore the browser screenshots in this report use the Leaflet fallback and mocked search fixtures; they do not prove live Amazon Location rendering.

## Tests

- Frontend unit suite: 40 files, 325 passed, 7 skipped.
- Build: passed.
- Lint: passed.
- Playwright Chromium search scenario: passed.
- Playwright mobile WebKit search scenario: passed.
- Widths captured: 360, 390, 430, 768 and 1440.

The seven skipped tests are six routine-suggestion tests in `SearchPage.test.tsx` and one real-backend journey test guarded by `E2E_REAL_BACKEND=1`; they are environment/test-fixture gates, not map failures.

## Fixture status

The screenshots use controlled mocked API responses from `frontend/e2e/search-v2.spec.ts`, including missing forecast, stale occupancy, full occupancy and unknown price. They are not live backend parking results.

## Design review

- getdesign.md: accessible; repository `DESIGN.md` remains the visual-system constraint.
- Pixlpin: accessible; map-first references reviewed from Starbucks, Lyft, Grab, Neo Financial and Airbnb.
- Frontend design workflow: applied to the existing map component boundary.
- Browser CUA: unavailable in this session.

