# just4park V4.1, Phase A: current-state audit (2026-12-13)

Branch `devloper`, working tree clean. The frontend on :5199 responds with 200. No code has changed.

## Blocker for the baseline screenshots
- dev-login → `{"error":{"code":"INTERNAL"}}`. The `just4park-user-service-1` log shows asyncpg `TimeoutError` when connecting to Postgres.
- So the baselines in `baseline/` (1280/1440/1920) show only the /login page. Under the brief no infrastructure was touched.
- A real baseline of the search screen needs the DB connection restored first.

## Findings from the code
- **Two CSS layers that override each other**: `index.css` (iOS-native) and `premium.css` ("Apple/Tesla"). The tokens are defined twice (`--border` and `--text-*` are overridden), and so are the heading sizes.
- **Buttons**: in `premium.css` they are 50px pills, `padding 14px 24px`. That is too heavy for the desktop and differs from the mockups.
- **Duplicate search controls**: `SearchPage.tsx:790-910` has separate "pick on map", "calculate arrival" and "reset filters" buttons. `SearchPage.tsx:915-930` has a `mobile-driver-search` that is hidden on desktop (`index.css:275`). Its visibility at 768px and up still needs checking in a live session.
- **Header**: `Layout.tsx:49-50` shows the user's email. Logout is not in a menu.
- **Markers**: `Map.tsx:32` has AVAILABLE, LIMITED, FULL, CLOSED (#4B5563), UNKNOWN and PRIVATE. **There is no "almost full" category** (#E58A39), although the mockup and the brief show one. It must not be invented in the UI without backend support.
- **Primary colour**: the brand is black, `--primary:#0A0A0A`. The mockups use dark navy (about #0F3550). The brief says to keep the palette. This needs a decision.
- DESIGN.md is an Uber-style analysis (black/white, pills). The mockups lean toward smaller corner radii, which is a deliberate departure.
