# Phase B15 RDS readiness and application acceptance

**Date:** 2026-12-10 (Asia/Jerusalem)  
**Checkout:** `/Users/alon/just4park`, branch `devloper`, HEAD `c79955e`  
**Decision:** **RED for shared database changes and final cutover.** The six application services are already using RDS over verified TLS, and the B14 listing differences are representation-only. The booking timestamp needs owner-approved correction. Authenticated live application flows could not be tested because no approved test account was supplied.

## 1. Actual runtime targets

Each check ran inside the running service container by importing the service's configured SQLAlchemy engine, opening a database connection, and querying PostgreSQL's current database/user/address, `pg_stat_ssl`, and `alembic_version`.

| Service | RDS hostname | Database / role | TLS | Hostname verification | Alembic |
| --- | --- | --- | --- | --- | --- |
| User Service | `just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com` | `just4park` / `just4park_app` | active | `CERT_REQUIRED` and `check_hostname=True` | `f5a601b2c3d4` |
| Public Lots | same | same | active | same | same |
| Marketplace | same | same | active | same | same |
| AI Service | same | same | active | same | same |
| Appeals | same | same | active | same | same |
| CV Edge | same | same | active | same | same |

All six server connections resolved to the RDS private address `10.24.2.15`; the observed server role was `just4park_app`. The services have already transitioned to RDS through parallel development. No cutover or restart was performed here. A read-only RDS activity sample showed 10 sessions for `just4park_app` (1 active, 9 idle); the application does not set distinct PostgreSQL `application_name` values, so the sessions cannot be attributed to an individual service from RDS activity alone. All six services are technically writer-capable under this shared role; code paths show writes from User Service, Marketplace, Public Lots, and Appeals. AI's active API path reads RAG data; the one-shot RAG indexer is exited. CV Edge's current code uses Public Lots HTTP routes, but it still has the shared database URL and performs a database health connection.

The six health endpoints on ports 8001–8006 returned HTTP 200. The frontend on port 5199 returned HTTP 200. `GIS_LOCAL_INGEST_ENABLED=false`, `GIS_S3_LATEST_ENABLED=true`, `S3_ARCHIVE_ENABLED=true`, and `PREDICTION_RELEASE_GATE_PASSED=false`. `PREDICTION_MODE=experimental_preview`; `SEARCH_V2_ROUTING_ENABLED=true`. The local GIS Poller is exited (137) since `2026-12-10T07:12:50Z`.

**Local PostgreSQL changed state after B14:** `just4park-postgres-1` is currently `Up` and healthy, started `2026-12-10T14:09:25Z`, mounting the original `just4park_pgdata` volume. It is preserved and was not stopped, restarted, or queried in this phase. Because the user expressly prohibited modifying Docker/shared infrastructure, it remains in its observed state. This makes local PostgreSQL operationally available, but the six application containers' actual connections are to RDS.

## 2. Listing reconciliation: 16 representation-only differences

The protected B14 artifact encoded local JSON values as JSON strings while the RDS comparison returned parsed JSON objects. Parsing the local values and comparing recursively shows all 8 `vehicle_limits` and all 8 `metadata` values are exactly equal to their RDS counterparts. Thus there are 16 type/serialization differences and **zero content differences**. The recommended reconciliation is no listing write; retain the existing RDS JSON values. No listing owner decision is needed to reconcile these databases.

The rows themselves are demonstration records, not verified real listings. Each has `demo=true`, `coordinates_approximate=true`, and `navigation_enabled=false`. The value summaries below are the same on both sides:

| Listing ID | `vehicle_limits` | Metadata: area; title/description; dimensions; `price_ils`; image paths | Meaning / recommendation / approval |
| --- | --- | --- | --- |
| `62177728-4116-4b69-9327-8a59ea11535e` | `{max_length_m: 5.2, max_width_m: 2.0, covered: true}` | Dizengoff Square; “חניה באזור Dizengoff Square” / “חניה מקורה עם שער חשמלי”; `2.5 × 5.2 מ׳`; `{hourly:12,daily:75,nightly:40,monthly:1200}`; demo-001 main + 5 gallery SVGs | Identical local/RDS; no migration write. Demo values must not be asserted as physical facts; owner approval required before any real-world presentation. |
| `78ee71dc-84f2-4455-aa5f-2f116c7f4ecc` | `{max_length_m: 5.2, max_width_m: 2.0, covered: false}` | Frishman; “חניה באזור Frishman” / “חניה מוצלת עם כניסה בשלט”; `2.4 × 5.0 מ׳`; `{hourly:9,daily:55,nightly:30,monthly:900}`; demo-002 main + 5 gallery SVGs | Identical local/RDS; no migration write. Same demo/evidence limitation. |
| `878d6511-6923-40fc-a9d2-fdee60bf63bf` | `{max_length_m: 5.2, max_width_m: 2.0, covered: false}` | Ben Ami; “חניה באזור Ben Ami” / “תעריף לילי בלבד”; `2.5 × 5.2 מ׳`; `{nightly:45}`; demo-007 main + 5 gallery SVGs | Identical local/RDS; no migration write. Same demo/evidence limitation. |
| `8dd1cb2c-aa76-4144-8bde-51e647fc6480` | `{max_length_m: 5.2, max_width_m: 2.0, covered: true}` | Bograshov; “חניה באזור Bograshov” / “חניה מקורה עם גישה נוחה”; `2.6 × 5.4 מ׳`; `{hourly:15,daily:90,nightly:50,monthly:1400}`; demo-006 main + 5 gallery SVGs | Identical local/RDS; no migration write. Same demo/evidence limitation. |
| `9f66f29d-93d5-4a20-bc89-211a07981e74` | `{max_length_m: 5.2, max_width_m: 2.0, covered: false}` | King George; “חניה באזור King George” / “השכרה חודשית במתחם סגור”; `2.4 × 5.0 מ׳`; `{monthly:950}`; demo-008 main + 5 gallery SVGs | Identical local/RDS; no migration write. Same demo/evidence limitation. |
| `b525c206-9649-4ee2-b385-fba7a2a6e29d` | `{max_length_m: 5.2, max_width_m: 2.0, covered: true}` | Reines; “חניה באזור Reines” / “מקום רחב לרכב משפחתי”; `2.8 × 5.6 מ׳`; `{hourly:18,daily:110,nightly:65,monthly:1650}`; demo-003 main + 5 gallery SVGs | Identical local/RDS; no migration write. Same demo/evidence limitation. |
| `e3502a12-3292-4724-943d-2e1020619e4a` | `{max_length_m: 5.2, max_width_m: 2.0, covered: false}` | Bar Kochva; “חניה באזור Bar Kochva” / “חניה קומפקטית לרכב קטן”; `2.3 × 4.9 מ׳`; `{hourly:10,daily:60,nightly:35,monthly:1000}`; demo-005 main + 5 gallery SVGs | Identical local/RDS; no migration write. Same demo/evidence limitation. |
| `ff301ab2-6ce5-4712-a7d3-1b360b92298f` | `{max_length_m: 5.2, max_width_m: 2.0, covered: false}` | Pinsker; “חניה באזור Pinsker” / “השכרה חודשית בלבד, גישה עצמאית”; `2.5 × 5.1 מ׳`; `{monthly:1100}`; demo-004 main + 5 gallery SVGs | Identical local/RDS; no migration write. Same demo/evidence limitation. |

All 48 SVG paths referenced by metadata (main image plus five gallery images for each listing) exist under `frontend/public/demo-parking/`. `listing_images` contains zero database rows, so these are frontend demonstration assets rather than uploaded marketplace images. Other metadata keys are equal on both sides: `area`, `coordinates_approximate`, `demo`, `demo_label`, `demo_listing_id`, `description`, `dimensions`, `gallery_image_urls`, `image_url`, `navigation_enabled`, `price_ils`, `title`.

The ORM and Pydantic contract define `vehicle_limits` as an unconstrained `dict[str, Any]`. The UI renders `max_length_m`, `max_width_m`, `max_height_m`, and `covered`; no backend validator establishes supported vehicle types or proves physical measurements. Metadata dimensions are a display string with no declared axis order. Preserve the existing values in reconciliation, but do not treat them as verified parking restrictions without host evidence and a Marketplace-approved schema/validation policy.

## 3. Availability and bookings

- The B14 comparison found all 933 availability windows semantically equal by listing, UTC start/end, package and price; no semantic-only windows existed. The prepared 933-entry ID map has 933 unique source IDs and 933 unique target IDs; a fresh read-only check found all 933 target IDs in current RDS.
- No foreign key references `availability_windows`, so no dependent FK IDs require translation. Preserve existing RDS IDs. Booking-to-listing/user/quote foreign keys and the listing/driver exclusion constraints remain the calendar integrity controls.
- Current RDS has exactly two bookings; both are `cancelled`. They match the two rows in the protected local restore across the comparable fields reported in B14. There is no booking-history table. Both have `created_at=2026-12-10T09:39:46.430243Z`, the same timestamp, consistent with the migration-time default rather than evidence of distinct historical creation times. The exact booking IDs are `d1c4ac1e-ada6-4dbc-8b4f-c668c45c714d` and `fb115b59-0e57-4d33-bea1-56d489c5088c`.
- The checked-in migration `f5a601b2c3d4` added `created_at NOT NULL DEFAULT now()`, and the ORM orders the booking inbox by descending `created_at`. This does not preserve historical creation time.
- **Candidate correction, not applied:** add a new Alembic revision after `f5a601b2c3d4`; make `created_at` nullable while retaining `DEFAULT now()` for new rows; set only the two identified migrated rows to `NULL`; make model/API typing nullable and order inbox timestamps `DESC NULLS LAST`. Unknown historical values remain explicitly unknown, and new bookings retain a timestamp. An isolated transaction using a temporary table verified that dropping `NOT NULL` preserves the default for future inserts and permits explicit `NULL` for the unknown old timestamp; the probe transaction rolled back. This was a SQL behavior probe, not an Alembic integration run. No Marketplace-owned migration/model file was changed while awaiting the developer's decision.

The latest B15 finding was posted to [issue #59](https://github.com/Alon-ds/just4park/issues/59#issuecomment-7589036914) for Marketplace review. No response was present at report time.

## 4. Database permission proposal and isolated role tests

The live services all use the same broad `just4park_app` identity. Proposed future roles should be separate, non-owner and limited to required operations:

| Role | Required access proposal |
| --- | --- |
| User Service | `users` read/insert/update; `saved_locations` and `routines` read/insert/update/delete. No user deletion. |
| Marketplace | Read `users`, `listings`, `availability_windows`, `listing_images`, `quotes`, `bookings`, `payments`; DML on listings/windows/images/quotes/bookings/payments only. Delete only windows and listing images where application workflows replace/remove them. No appeal, occupancy, or user mutation. |
| Public Lots | Read public-lot, occupancy, tariff/operator, stats, gate, and archive tables; write only the ingestion/gate/tariff/outbox/watermark/stats tables required by code paths. Keep local polling disabled. Sequence usage is needed for `occupancy_snapshots`, `lot_stats`, and `gis_archive_watermark`. |
| AI Service | Read `rag_chunks`; no direct mutation. |
| RAG indexer | Separate one-shot role with DML only on `rag_chunks`. |
| Appeals | Read users and appeal records; DML on appeals, appeal documents/evidence, and drafts. No Marketplace or occupancy mutation. |
| CV Edge | No database role proposed; current feature code goes through Public Lots HTTP. Remove its health-only DB access during a separately approved runtime change. |
| Migration job | Separate credential/role for schema ownership and DDL, not shared with application runtime. Preinstalled extensions remain administratively managed. |

In the isolated B14 test database only, six `NOLOGIN`, non-superuser, non-`CREATEDB`, non-`CREATEROLE` roles were created for User, Marketplace, Public Lots, AI, RAG indexer, and Appeals. Public Lots sequence grants were verified for all three sequences. Five allowed reads passed; five cross-service write attempts were rejected with SQLSTATE `42501`. No shared RDS permission was changed. These grants are a rehearsal baseline and need a full endpoint-to-SQL review before production role deployment; the matrix is not yet an approval-ready final policy.

## 5. AWS account isolation

Reusing the B14 accepted IAM audit: IAM user `alon` is a member of the 14-member `students` group, which grants AWS-managed `AdministratorAccess`; sampled sensitive IAM, RDS, Secrets Manager, S3, and Lambda actions were allowed. This account cannot establish resource isolation from unrelated group administrators.

- **Option A: shared account for test data only.** Use dedicated, scoped deployment/migration roles and non-customer test data. Lowest operational transition effort, but other administrators in the shared account can still inspect/change resources; not adequate for production data isolation.
- **Option B: dedicated just4park account.** Separate account/OU, IAM roles, KMS keys, logs, RDS, S3, and application resources; a narrowly scoped cross-account deployment path; controlled data migration after security approval. This is the recommended long-term production posture. It adds duplicated resource and operations costs. No account or resources were created.

No responsible numeric monthly estimate was produced: the dedicated-account resource topology, availability requirements, data volume, request volume, transfer, logging retention, and accepted pricing basis are not defined. The existing RDS is `db.t4g.micro`, single-AZ, encrypted, deletion-protected, with seven-day backup retention; duplicating it and associated services would add charges. Do not treat a price estimate as verified until those assumptions are agreed and priced.

## 6. Live acceptance performed and limitations

| Check | Result | Scope |
| --- | --- | --- |
| Six service health endpoints | HTTP 200 | Live |
| Frontend port 5199 | HTTP 200 | Live page response; no authenticated browser journey |
| Per-container PostgreSQL identity/TLS/Alembic | All six match RDS and `f5a601b2c3d4` | Live DB connections using each container's application engine |
| Protected user/saved-location reads without token | HTTP 401 | Authentication gate only; no test account flow |
| Search V2 without token | HTTP 401 | Authentication gate only; no search result checked |
| Internal S3 diagnostics without internal key | HTTP 401 | S3 occupancy/freshness not checked in this session |
| Marketplace reads, appeals and CV list without token | HTTP 401 | Authentication gate only |
| AI assistant | Not invoked | Avoided paid/gated inference and no approved test identity was supplied |
| AWS Location driving/walking | Not invoked in this phase | Authentication/test-account gate; prior Dec 9 live route evidence is not a B15 recheck |
| Booking request/approval/double-booking live flow | Not invoked | Would create/update booking records; no approved test account/isolated live tenant supplied. B14 isolated integration suite already exercised concurrent-booking protection. |

No authentication was bypassed, no test records were written to RDS, no municipal submission was attempted, no prediction release gate was changed, and no inference was fabricated. `PREDICTION_RELEASE_GATE_PASSED=false` remains intact. Current production-style Search V2 results, S3 occupancy freshness, traffic/walking routes, authenticated user profiles/saved destinations, existing appeal contents, and browser flows therefore remain unverified in B15.

## 7. Backup and rollback

Fresh AWS read-only evidence from `DescribeDBInstances` and `DescribeDBSnapshots`:

- RDS `just4park-dev` is `available`, PostgreSQL `16.16`, encrypted, deletion-protected, single-AZ, backup retention 7 days. `LatestRestorableTime=2026-12-10T14:16:43Z` at query time.
- Existing manual snapshot `just4park-dev-pre-final-cutover-20261210-1127` is `available`, encrypted, created `2026-12-10T11:26:16Z`, using the instance KMS key.
- The verified local backup remains protected outside the repository with SHA-256 `03adb45fa62d0dcebb7dfe2924d015ae81395e08af2cab6a3b32e6f688be777b`.
- The existing snapshot predates the current latest restorable time by several hours; take a fresh encrypted manual snapshot after the approved final writer pause and before any shared schema/data mutation. No writer was paused and no snapshot was created here.
- If a future cutover/repair is followed by RDS writes, pause writers, reconcile and verify those writes back to the preserved local source before redirecting applications. Do not simply point services to the stale local copy. Record the reverse-reconciliation watermark before resuming writes.

## 8. Exact owner approvals still required

1. Approve the proposed booking timestamp correction for the two IDs listed above: nullable `created_at`, retain default for new records, set these two historical unknown values to `NULL`, and order nulls last. Marketplace developer must accept the schema/API semantics. No code migration has been prepared in the Marketplace-owned files yet.
2. Approve a final service-role design and a separate migration role, then authorize any future RDS `CREATE ROLE`/`GRANT`/revoke operations. No live permissions changed.
3. Choose Option A (shared account test data only) or Option B (dedicated account). Option B is recommended before real customer data; authorize account provisioning and its budget separately.
4. Provide/identify an approved test account or isolated live acceptance tenant for authenticated profile, Search V2, marketplace booking, appeals, and route workflows. Keep booking/manual approval tests isolated from real calendar data.
5. Confirm the intended state of the local PostgreSQL container, which was found running despite B14's earlier stopped state. This phase left it running and did not alter its original volume.
6. For any shared RDS changes, approve the exact migration and dry-run, writer pause window, fresh encrypted snapshot, and post-write rollback reconciliation sequence. No shared mutation is authorized by this report.
