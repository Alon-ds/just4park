# Phase C01: post-RDS integration, 2026-12-10

## Runtime and local PostgreSQL

Checked the root `devloper` checkout at `fc5ce84`, Compose project `just4park`, and the six running backend containers. Each container opened SQL through its configured application engine and returned database `just4park`, role `just4park_app`, a private RDS server address, `pg_stat_ssl.ssl=true`, and Alembic `f5a601b2c3d4`. Each had a configured password file and CA bundle. The effective Compose service configuration selected the RDS endpoint for all six services and omitted `postgres` from the active profile. Local `just4park-postgres-1` had zero application sessions in `pg_stat_activity` at inspection time. These observations show no current application dependency on local PostgreSQL; they do not identify all possible future manual jobs.

The local PostgreSQL container was running again with `StartedAt=2026-12-10T14:09:25Z`, `RestartCount=0`, `OOMKilled=false`, and restart policy `unless-stopped`. Its previous clean stop was at `11:42:50Z`. Other root application containers remained up from their earlier start, so there is no evidence of a whole-stack restart. PostgreSQL logs shortly after startup show booking constraint test traffic. Docker's available event query returned no start actor or command, so the exact initiator is unverified. The container and its `just4park_pgdata` volume were left untouched for concurrent work.

## Search V2, ETA, and prediction

The running Public Lots container has `SEARCH_V2_ROUTING_ENABLED=true`, a configured readable Location API key file, a daily route-call budget of 2,000, and a per-user minute budget of 100. The frontend sends `routing_enabled=true` when a start point or walking-distance constraint is present. The previously observed live `routing_active=false` request had no origin and explicitly disabled routing; that response does not demonstrate a provider failure. No paid AWS route call was made in C01.

Mocked tests verified `TravelMode=Car`, `Traffic.Usage=UseTrafficData`, selected departure time, pedestrian summary/geometry, and that a 900-second driving ETA moves both the candidate's arrival prediction target and price interval by 15 minutes. Provider and prediction failures degrade without inventing an ETA. Live read-only Search V2 returned HTTP 200, three recommendations, `routing_active=false` for the intentionally unrouted request, and prediction modes `experimental` and `unavailable`. `PREDICTION_RELEASE_GATE_PASSED=false`; this is not a production-validated forecast. Live traffic/walking routing remains unverified pending approval for a paid route request.

## Municipal outage and occupancy safety

At approximately 14:50 UTC, the full CloudWatch record for a scheduled collector invocation showed HTTP 404 from the Tel Aviv GIS endpoint, `HTTPStatusError`, and its stack trace in the collector handler. A live authenticated, read-only public-lot search then returned five `source=live` observations aged about 49 minutes; all five had `is_stale=true`, while their old availability statuses remained exposed. This failed the C01 requirement that stale observations not be presented as current availability.

The source fix changes the occupancy provider to expose observations older than the 10-minute freshness limit as `status=UNKNOWN`, `source=none`, `confidence=0`, while retaining their age, observation timestamp and stale warning. It applies to both PostgreSQL snapshots and the S3 latest-cycle reader. Mocked regression tests cover an 11-minute-old local snapshot and S3 cycle. The running Public Lots image has **not** been rebuilt or recreated, because this task forbids deployment and the shared checkout contains concurrent unrelated changes. Live API acceptance for this fix remains open until a controlled, authorized runtime update and read-only recheck.

## Marketplace, Appeals, and tests

Read-only RDS queries found `listing_images=0`, eight listings with `gallery_image_urls` metadata, two bookings and one distinct `created_at` among those bookings. The historical timestamp is a migration-time value, not verified original booking time. A coordination request covering gallery precedence, image migration and nullable/unknown historical booking timestamps was posted to [issue #59](https://github.com/Alon-ds/just4park/issues/59#issuecomment-7590082301); Marketplace developer response is pending. Concurrent Marketplace/frontend/shared-auth worktree edits were not changed.

Live read-only API checks using a short-lived token for an existing demo user returned HTTP 200 for profile, Marketplace bookings, Appeals list, public-lot search and Search V2. This check did not create a user or write to RDS. Unit and mocked integration results: 72 backend tests passed across prediction serving, navigation, S3 reader, stale occupancy and Search V2 ETA/failure paths; 53 frontend tests passed for Appeals, Search V2 normalization and recommendation display. A separate focused selection passed 59 backend tests with one DB-dependent test deselected. Ruff and focused mypy passed. An attempted wider selection had one fixture setup error because the protected test database guard requires an approved isolated target; it was not bypassed. Full DB-backed integration tests were not run against the shared local or RDS databases.

## Blockers and approvals

1. Approve a controlled local Public Lots image rebuild/recreation from an isolated, reviewed source state, then verify live stale-occupancy behavior during the municipal outage. Current live acceptance is **red** until this happens.
2. Approve a dedicated isolated database test target (or explicitly authorize exclusive use of an existing test target) for DB-backed Search V2, GIS freshness, Marketplace and Appeals integration suites. No shared database test writes were made.
3. Approve one bounded, paid Amazon Location driving/walking smoke request if live traffic-aware routing must be certified. Mocked behavior is green; live provider behavior is unverified.
4. Marketplace owner to decide image-gallery precedence/backfill and the correction for historical booking timestamps before any shared RDS schema or data write. No such write occurred.
5. Identify the actor or automation that started local PostgreSQL at 14:09Z, then decide whether it should stay available for tests/rollback. The available Docker records do not name that actor.

No migration was repeated. No shared database write, volume deletion, IAM change, paid route/inference call, push, merge, branch switch or deployment was performed in C01.
