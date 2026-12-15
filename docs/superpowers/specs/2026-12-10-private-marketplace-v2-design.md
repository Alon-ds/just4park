# Just4Park Private Marketplace V2 Design

## Intent

Give Hebrew RTL drivers a complete private parking listing experience and give hosts practical tools to manage their existing listings, photos, availability, and real booking requests. Continue using the existing marketplace identities, quote engine, booking model, and `AvailabilityWindow` as the inventory source.

## Goals

- Build photo galleries and ownership checked upload, ordering, cover selection, deletion, and retrieval using local development storage behind a replaceable storage interface.
- Improve private listing cards and add a detail route with accurate quotes and the existing booking workflow.
- Expand `/host` with messages, calendar, listings, reservations, earnings, and profile sections; persist listing edits through the marketplace API.
- Add monthly, weekly, and daily calendar views and let owners block or reopen time by editing existing availability windows.
- Provide five original illustrative local images per existing demo listing, without creating listings or suggesting real addresses.
- Keep all behavior Hebrew RTL, development gated where appropriate, and preserve publication review and booking integrity rules.

## Non-goals

- No deployments, branch changes, merges, destructive resets, changes outside private marketplace scope, or new booking approval policy.
- No fabricated conversations, guest details, reviews, badges, directions, walking times, or address disclosure.
- No separate calendar or availability engine. No cross-host messaging database invented for this sprint.
- No production media store configuration or AWS calls.

## Approaches

1. Store uploaded bytes in PostgreSQL. This is simple to deploy but bloats the marketplace database and mixes media lifecycle with booking data.
2. Save files under a local development directory behind a storage protocol and persist image metadata in PostgreSQL. This keeps bytes out of the database, supports restart-safe local development, and leaves a future storage adapter seam. **Selected.**
3. Use third-party image URLs. This is quick but violates the stable-media requirement and cannot support host upload or private draft access.

Use the existing `AvailabilityWindow` rows as the only availability source. Blocks remove or split available intervals; reopening adds intervals. Updates must preserve active `held`, `confirmed`, and `in_use` reservations and keep the existing `[start_at, end_at)` semantics. Existing quote and booking endpoints power detail booking actions.

## Design calls

- Create a `listing_images` table with listing owner through `listing_id`, safe generated storage key, content type, byte size, order, cover flag, and creation time. Store bytes under an ignored local data directory in development.
- Allow only validated JPEG, PNG, and WebP files up to 10 MiB; verify signatures; never trust the uploaded filename. Draft image retrieval requires the owning host. Active listings' photos can be read by authenticated marketplace users.
- Add listing editor fields to existing `ListingUpdate` and persist them to the current listing and availability tables.
- Calendar operates in `Asia/Jerusalem` in the interface and converts to UTC for writes. Existing availability omissions represent blocks; pending requests are visible and do not block.
- Host inbox shows actual pending booking requests and existing bookings. No standalone conversation UI claims to be persisted chat.
- Use original SVG illustrations for demo galleries; every image is marked illustrative and local.

## Constraints

- Active checkout `/Users/alon/just4park`, branch `devloper`; preserve unrelated work already in the tree.
- Local site is `http://127.0.0.1:5199/`; test database is selected with `JUST4PARK_DATABASE_CLASS=test`.
- Keep all new routes and demo inventory isolated from production.
- Existing Compose API containers may be stale; do not restart unrelated services or change hosting.

## Remaining to builder

Implement the interfaces, migrations, authorization, UI, and tests in the ordered plan. If the runtime cannot be rebuilt because of external dependency download failure, test changed source via isolated test DB and ephemeral service containers and report that limitation accurately.
