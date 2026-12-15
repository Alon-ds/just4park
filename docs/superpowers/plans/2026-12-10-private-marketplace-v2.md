# Private Marketplace V2 Implementation Plan

> **For agentic workers:** Native execution in the active `devloper` checkout. Work through tasks in order and verify each layer before moving on. Steps use checkbox syntax for tracking.

**Goal:** Deliver complete driver listing details and host management for existing private parking listings.

**Architecture:** Keep the existing listings, quote, booking, and availability models authoritative. Add listing image metadata and local development storage, authenticated APIs, and frontend experiences that call those APIs. Use existing availability intervals for open and blocked time.

**Tech Stack:** FastAPI, SQLAlchemy, PostgreSQL/Alembic, React, TypeScript, Vite, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-10-private-marketplace-v2-design.md`

## Global Constraints

- Repository branch is `devloper`; do not switch branches, commit, push, merge, deploy, or delete volumes.
- Preserve unrelated working-tree changes and keep work within private marketplace files.
- Keep demos unavailable outside `ENV=dev` and preserve draft publication protections.
- Preserve half-open booking intervals and protect `held`, `confirmed`, and `in_use` bookings when changing availability.
- Use `JUST4PARK_DATABASE_CLASS=test` for backend tests.
- Use `Asia/Jerusalem` for host calendar display and UTC for persistence.

## Review Focus

- Spoofed MIME types, oversized files, path traversal names, and malformed image bytes: reject before storage.
- A different host or unauthenticated user requests a draft image: deny without revealing file existence.
- Reorder/delete/cover edits race with a concurrent image change: keep one cover and deterministic ordering.
- Availability edit intersects a held or confirmed interval or uses a half-open boundary: preserve protected bookings and permit non-overlapping adjacency.
- A stale quote or unavailable detail interval: use backend quote errors and never present a stale frontend total as authoritative.

---

## File Map

- `services/shared/models/listing.py`: listing image metadata table.
- `services/shared/schemas/listing.py`: validated listing editing and image responses.
- `services/marketplace_service/services/media_storage.py`: local filesystem adapter and validation.
- `services/marketplace_service/services/listing_images.py`: image ownership, ordering, cover selection, persistence.
- `services/marketplace_service/routes/listings.py`: image routes and complete listing update semantics.
- `alembic/versions/`: image metadata migration.
- `tests/marketplace_service/`: image security, listing edit, calendar and detail API coverage.
- `frontend/src/types/index.ts`, `frontend/src/api/services.ts`: marketplace types and endpoints.
- `frontend/src/components/ListingCard.tsx`, new `ListingGallery.tsx`, new `ListingDetailPage.tsx`, `frontend/src/App.tsx`: cards and detail experience.
- `frontend/src/pages/HostPage.tsx`, new host workspace/editor/calendar components: host routes, listing persistence, availability controls, reservations and earnings.
- `frontend/public/demo-parking/`: 40 original local SVG illustrations for eight existing records.
- `frontend/src/index.css` and focused component/page tests: restrained RTL design system and interaction verification.

## Task 1: Image Metadata and Storage API

**Interfaces:** `ListingImageOut(id, listing_id, url, content_type, size_bytes, position, is_cover)`; storage functions accept generated keys and validated bytes, never user filenames.

- [ ] Add failing tests for valid image upload, invalid MIME/signature, empty and >10 MiB files, ownership rejection, cover selection, ordering, removal, and authenticated draft retrieval.
- [ ] Add `ListingImage` metadata model and migration with unique position per listing and a single cover invariant enforced transactionally.
- [ ] Implement local storage protocol and development adapter using an ignored data directory, atomic writes, generated UUID filenames, and cleanup on DB failure.
- [ ] Add authenticated upload/list/reorder/set-cover/delete/content routes. Draft content requires owning host; active content requires authenticated user.
- [ ] Run image route tests against isolated test DB and confirm migration upgrade/downgrade.

## Task 2: Listing Edit Persistence and Calendar Integrity

- [ ] Add tests proving title, description, location, access, vehicle limits, and metadata edits persist and another host cannot edit them.
- [ ] Add tests proving availability edits reject intersections with active `held`, `confirmed`, and `in_use` reservations while allowing adjacent `[start,end)` ranges.
- [ ] Extend `ListingUpdate` with validated editable properties and update them in the existing service under a row lock.
- [ ] Update availability preservation query to include every inventory-blocking booking status. Keep pending requests visible but non-blocking.
- [ ] Add host calendar API only if needed; prefer existing `/v1/listings/mine`, `/v1/listings/{id}/bookings`, and `PUT /v1/listings/{id}`.
- [ ] Run marketplace listing and booking tests.

## Task 3: Driver Gallery, Search Cards, and Detail Booking

- [ ] Add frontend tests for multi-image cards, gallery controls, empty states, detail navigation, expanded description, vehicle constraints, approximate location, and quote failure.
- [ ] Implement reusable gallery with keyboard accessible controls, thumbnails, cover ordering, and fullscreen dialog.
- [ ] Upgrade private search cards using actual backend total and selected interval; include local imagery and listing characteristics.
- [ ] Add `/parking/:listingId` page fetching listing detail and photos; provide sticky interval inputs and backend quote action, then link to the existing `/book` workflow with a fresh quote.
- [ ] Keep approximate location text, omit navigation links and unprovided reviews/walking estimates.
- [ ] Test URL navigation and quote behavior with mocked APIs; ensure exact quote comes from backend.

## Task 4: Demo Media Coverage

- [ ] Generate 40 distinct original local SVG illustrations, five per existing demo identity, labeled illustrative and with no real address details.
- [ ] Update seeded existing listing metadata to point to the local image gallery without creating records or changing demo identity.
- [ ] Add a test that each of the eight existing demo listings returns exactly five stable local image assets.
- [ ] Verify each static image returns successfully through Vite and inventory still contains exactly eight records.

## Task 5: Host Workspace and Listing Editor

- [ ] Add tests for host navigation, default messages tab, listing selection, edit load/save, photo upload/order/cover/delete, and role-specific access.
- [ ] Add tabs for Messages, Calendar, My parking spaces, Reservations, Earnings, and Profile; show real bookings and derive earnings only from persisted payment/booking data.
- [ ] Build a dedicated editor with sections for photos, title/description, approximate location, characteristics, pricing, availability, access instructions, review/publish state, and guest preview.
- [ ] Persist every control through marketplace API endpoints; do not expose a publish action that bypasses existing verification/review gates.
- [ ] Add a driver/host mode link for accounts that already have both roles; retain the same user identity and server authorization.
- [ ] Run host page tests and inspect all six tabs at desktop widths.

## Task 6: Functional Host Calendar

- [ ] Add tests for monthly, weekly, daily views, selected listing, timezone conversion, block/reopen writes, recurring schedule generation, and booking protection.
- [ ] Implement calendar views in `Asia/Jerusalem` and keep persistence in UTC.
- [ ] Implement selecting a valid date/time range to remove/split matching availability windows; reopening creates the selected package interval through existing listing update API.
- [ ] Implement recurring weekly availability as explicit future `AvailabilityWindow` rows over a bounded 60-day horizon; edits preserve past windows and protected bookings.
- [ ] Display actual held/confirmed/in-use bookings separately from pending requests; make booking detail links read-only unless current APIs authorize an action.
- [ ] Verify monthly rentals retain the backend's 30-day package semantics and half-open boundaries.

## Task 7: Host Inbox and Integration Verification

- [ ] Add tests that inbox shows actual pending requests newest-first, displays only authorized booking fields, and contains no fabricated conversations.
- [ ] Organize the host messages page as an inbox, request list, and selected request detail panel using actual bookings.
- [ ] Keep approvals disabled unless existing feature gates and booking integrity permit the current API action.
- [ ] Run marketplace backend tests, auth tests, relevant frontend tests, TypeScript build, lint, and `git diff --check`.
- [ ] Run actual local API checks and browser screenshots when automation is available; otherwise report exact URLs and authenticated manual steps without claiming screenshots.

## Coverage notes

- Persistence conversations are unavailable because there is no conversation/message model. The inbox can show only real booking requests and booking records.
- Earnings are derived only if persisted payment data supports a defensible total; otherwise show the actual bookings/payment statuses and document the missing payout ledger.
- Full multi-listing synchronized timeline is not in scope unless existing availability tables support it without ambiguity.
