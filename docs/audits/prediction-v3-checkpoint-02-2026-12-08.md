# JUST4PARK Prediction V3 — Checkpoint 02

**Date:** 2026-12-08 (Asia/Jerusalem)  
**Checkout:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**HEAD:** `c359fb23105aee05c3575b4460f68393b699f020`  
**Scope:** read-only recovery investigation, active-checkout database setup, live event-source checks, event activation logic and tests.

## Critical database incident

The local `.env` `DATABASE_URL` resolves to `localhost:5433/just4park`. At the time of the Alembic command, port 5433 belonged to container `just4park-recovered-postgres-1`, Compose project `just4park-recovered`, historical working directory `/Users/alon/Desktop/just4park-canonical-5199`, and volume `just4park-recovered_pgdata`.

I mistakenly ran `uv run alembic upgrade head` before confirming that effective URL against the active checkout database. Alembic reported and applied these three schema upgrades to the historical database: `a4c2e1d8f907 -> 7e3a9c5d1b2f -> a8f1d3c6e902 -> b7c9d1e4f602`. A later read-only query confirmed the historical database is at `b7c9d1e4f602`, has 38,170 `occupancy_snapshots`, and contains the prediction tables. No attempt was made to reverse the migration; that would be another write to the protected historical database. No occupancy row imports or edits were performed.

The container itself reports `RestartCount=0`, but logs show repeated PostgreSQL postmaster recovery/reinitialization episodes: server children exited (including exit code 2), recalcitrant children were SIGKILLed, data-directory fsync took minutes, then WAL redo/checkpoint completed and the server became ready. The current SQL state is `pg_is_in_recovery=false`; PostgreSQL is 16.16. No WAL-corruption or file-permission error was found in the inspected log excerpts. Disk availability was 29 GiB (86% used); macOS memory pressure reported 33% free. These facts do not establish the crash trigger. It is not confirmed whether resource pressure, a process signal or another condition caused the child exits.

## Database setup

The active checkout container is `just4park-postgres-1`, project `just4park`, volume `just4park_pgdata`, PostgreSQL 16.16. Its database was initially empty and had `vector` installed. The checkout's Alembic graph has one head, `b7c9d1e4f602`. To avoid port 5433, migrations were run in a one-off container sharing the active PostgreSQL container's network namespace and mounting this checkout. The active `just4park` database is now at `b7c9d1e4f602`, with 26 application tables, `prediction.events` present, and `btree_gist`, `plpgsql`, and `vector` extensions. PostgreSQL is not in recovery.

A separate `just4park_test` database was created in the active checkout PostgreSQL, owned by non-superuser `j4p_test_runner`, with `vector` installed. It is empty and isolated. Test fixtures have not successfully connected to it. The active PostgreSQL container currently has no Docker network attachment or published host port; Docker network attachment was rejected because host port 5433 is already allocated to the historical container. Running pytest in the one-off service image also stopped because that image does not contain pytest, and package installation could not reach DNS in the shared network namespace. No destructive fixture ran.

## Historical dataset reconciliation

Prior read-only file inventory (see [PRED-002 inventory](prediction-data-inventory-2026-12-08.md)) found:

| Dataset | Raw rows | Prior distinct key `(lot_id, observed_at, source, status)` | Notes |
|---|---:|---:|---|
| Dec 8 custom dump | 37,794 | 35,862 | 1,932 repeats; 145 lot IDs; 2026-11-30 through 2026-12-08 |
| Historical gzip CSV | 90,334 | 21,426 | 68,908 repeats; 94 lot IDs; through 2026-12-03 |
| Dec 6 SQL dump A | 20,304 | 19,476 | 828 repeats; exact row-for-row duplicate of dump B |
| Dec 6 SQL dump B | 20,304 | 19,476 | Same rows as A; do not add A and B |
| CSV plus Dec 8 dump | — | 37,812 | Prior union under the status-inclusive key; CSV adds 1,950 identities |
| Historical database, read-only check | 38,170 | not recomputed | Current table count after the accidental schema migration; this is not a file reconciliation |

These figures are provisional for Checkpoint 02. The prior key includes `status`; the requested final logical key must be based on provider semantics and should likely separate `(source, lot, provider observed_at)` from fetched versions/status. Provider revision IDs are absent. The observation tables do not preserve raw GIS payloads. I did not recalculate exact duplicate/version/conflict counts under the revised key, weekday coverage for each requested definition, source overlap against the 38,170 live rows, or leakage-safe training eligibility. No number of training-eligible observations is claimed. No historical data was staged or imported. Lot IDs across datasets remain namespaced by source file; numeric IDs are not cross-dataset identities.

## GIS poller

The checked-in Compose file previously set `GIS_POLL_INTERVAL_SECONDS=600`, while the poller default and prediction source metadata still described 120 seconds. At inspection, the active Compose project had only PostgreSQL running; the poller was not running. There is no verified successful ingestion cycle, source freshness, PostgreSQL write, deduplication or retry evidence from this checkpoint. Polling was not started.

## Verified source registry and real events

Live requests were made to the municipal ArcGIS REST service at `https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer`. Layer queries returned HTTP 200; `outSR=4326` was requested to obtain WGS84 coordinates.

| Source | Retrieval and observed fields | Date/time, geometry and limitations |
|---|---|---|
| Municipal GIS layer 410, DigiTel events | Public ArcGIS Feature Layer; query returned HTTP 200 and sample records. Fields include title, summary, location, `startdate`, `dateImport`; point geometry. | Start date and point location available; no end time, attendance or capacity field. Current published/active listings only were inspected; historical archive and refresh cadence are not documented in layer metadata. |
| Municipal GIS layer 852, road works/events | Public ArcGIS Feature Layer; query returned HTTP 200, 194 records in the live response. Fields include `date_start`, `time_start`, `date_end`, `time_end`, `tzimtzum_netivim`, `sivug_yom_layla`, `commnets`, and `date_import`; polyline geometry. | Start/end times and route geometry available. Lane reduction/closure can be null or free text. One future Hanukkah fair record included the free-text note `צפי קהל 50000`; this is not a typed attendance field. The response showed `date_import` 2026-12-08 18:44:16; update interval is unspecified. |
| Municipal GIS layer 853, point road works/events | Public ArcGIS Feature Layer; query returned HTTP 200 and sample records. Includes epoch start/end fields, closure fields, import date and point geometry. | Start/end and point location available. Attendance is not a typed field. Current feature response only; historical cadence/retention unspecified. |
| Habima official schedule | Official page fetched HTTP 200. December calendar lists Dec 9: `הנערה מהדואר` 20:00 and `יתוש בראש` 20:30; Dec 10: backstage tour 17:30, `הנערה מהדואר` 20:00, `יתוש בראש` 20:30 and `שלופתא` 21:30. | Future schedule and start times available; schedule page supplies no coordinates, end times, attendance or venue capacity. No machine API or refresh interval verified. |
| Cameri official schedule | Official calendar fetched HTTP 200. Dec 9: `פיטר פן` 10:00, 13:00, 16:30; `הציפור הכחולה` 10:30, 16:30. Dec 10: `הציפור הכחולה` 10:30, 13:30, 16:30; `אגממנון` 20:00. | Future schedule and start times available; location is venue-level only. No end times, attendance or capacity in the calendar. |
| Charles Bronfman Auditorium | Official venue calendar page was discovered, but an exact Dec 9–10 event record was not verified in this checkpoint. | Retrieval/API freshness, end times and attendance remain unverified. |
| Israeli Opera | Official schedule/season pages were discovered. No specific Dec 9–10 performance was verified. | Event-specific details remain unverified. |
| Menora Mivtachim Arena | No official Dec 9–10 event schedule record was retrieved. | Unverified. |
| Bloomfield Stadium | Club schedule search result showed a Maccabi Tel Aviv home fixture on Dec 12, outside the requested dates. No Dec 9–10 event was verified. | Not used as a Dec 9–10 event. Venue endpoint and attendance/capacity remain unverified. |
| Expo Tel Aviv | Official events page was discovered, but no Dec 9–10 event was verified in its current listing. | Future calendar structure exists; exact requested-date event and API/update cadence not verified. |
| Municipal road closures | The official “Closed Roads” page returned HTTP 472 Access Denied. GIS 852/853 remained accessible and supplied actual work/event geometry. | Do not treat the inaccessible page as evidence that no closures exist. |
| Israeli holiday calendar, marathon, night run, other festivals | Not verified against an authoritative event/calendar feed in this checkpoint. | No unsupported event records were added. |

The public ArcGIS query endpoints required no credentials. The inspected layer metadata did not establish a redistribution license or guaranteed refresh interval; check terms before redistribution or relying on a freshness SLA. The two venue calendars are public webpages rather than verified APIs.

### Demonstration on live event and parking data

A live layer 852 record identified a Hanukkah fair at Kikar HaTarbut (Habima), Dec 10–13, 2026, 16:00–23:00, with two line-geometry vertices and the comment `צפי קהל 50000`. A live layer 970 query returned 94 parking lots. Lot 42 (`התרבות`) was nearest: 41.04 m from the event point and 37.53 m from the verified route geometry. At Dec 10, 14:30 Asia/Jerusalem, the event activation helper returned `1.0`, a 2,000 m radius and `attendance_uncertain=False`. Attendance was manually read from free text; it is not a normalized provider field. This is an experimental feature demonstration, not an adjusted parking probability.

## Event activation implementation

`services/prediction_service/context.py` now exposes an `EventActivation` result and `event_activation()` helper. It implements the approved inclusive 1 km/2 km spatial radii, unknown-attendance uncertainty, start minus 90 minutes, end plus 60 minutes, start-inclusive/end-exclusive timing, cancellation, point/route distance, timezone validation, point-in-time `known_at`, and unknown output when coverage or event end is unknown. Each event is evaluated independently; overlapping events remain separate. The output is a feature only and is not converted into a parking probability adjustment. Route distance uses a local tangent-plane approximation over verified WGS84 geometry.

Focused tests cover 8,000 and 8,001 attendance, exact/outside radii, temporal boundaries, overlaps, unknown attendance, cancellation, missing end, midnight/time zones, route geometry, future-known events and unverified coverage.

- First TDD run failed at collection because `event_activation` did not exist, as expected.
- Final focused run: `uv run pytest -q tests/prediction_service/test_event_activation.py tests/prediction_service/test_features_and_gates.py tests/prediction_service/test_research_foundation.py` — **96 passed**.
- `uv run ruff check services/prediction_service/context.py tests/prediction_service/test_event_activation.py` — passed.
- Full prior combined suite has not been successfully rerun against the isolated test database. The container attempt exited 1 (`No module named pytest`); it did not run tests.

## Work status

| Phase | Status at this checkpoint |
|---|---|
| PRED-001 | Complete as the source/Git audit in the prior report. |
| PRED-002 | Partial. Files are inventoried; revised logical identity and leakage-safe training count are outstanding. |
| PRED-003 | Partial. 600-second Compose setting exists in checkout source; no live poller/ingestion proof. |
| PRED-004 | Not advanced here. |
| PRED-005 | Partial. GIS endpoints and several official schedules verified; several named venues/calendars remain unverified. |
| PRED-006 | Not advanced here; no staging import. |
| PRED-007 | Partial implementation; focused policy tests pass, but full integration suite and model integration remain outstanding. |
| PRED-008 | Blocked: exact combined integration suite did not run because pytest is absent from the one-off image and the active DB has no host-accessible port. |
| PRED-009 | Deferred: the 48-hour forecast was not generated because the revised training-eligibility count and validated history are not established. |
| PRED-010 | Not assessed in this checkpoint. |
| PRED-011 | Not assessed in this checkpoint. |
| PRED-012 | Not assessed in this checkpoint. |
| PRED-013 | Not assessed in this checkpoint. |
| PRED-014 | Not assessed in this checkpoint. |
| PRED-015 | Not assessed in this checkpoint. |
| PRED-016 | Not assessed in this checkpoint. |
| PRED-017 | Not assessed in this checkpoint. |

The local task-status register uses legacy numeric task IDs and does not define a reliable mapping for PRED-010–PRED-017. Those rows remain explicitly unassessed rather than inferred from unrelated task numbers. The register still shows DB-backed model registry/shadow persistence and contextual collection gaps as incomplete; no production model work was performed. |

## Files and final evidence

- Added `services/prediction_service/context.py` event activation and route-distance helper.
- Added `tests/prediction_service/test_event_activation.py`.
- Added this checkpoint report.
- No commit, branch change, deployment, historical data import, poller start or production forecast activation.
- Current HEAD: `c359fb23105aee05c3575b4460f68393b699f020` (`devloper`). The working tree also contains unrelated concurrent changes; they were not edited as part of this checkpoint.

## Remaining blockers and next work

1. Treat the accidental historical Alembic upgrade as an incident; do not reverse or otherwise write to that database without a separately reviewed recovery plan.
2. Verify/correct active Compose DB network and port wiring without stopping or redirecting the historical runtime; then run the exact combined test suite against `just4park_test`.
3. Recompute dataset counts under provider-verified logical identity, version and conflict rules; establish exact training eligibility before staging.
4. Stage provenance-preserving rows in the isolated recovery database, then produce an import manifest/checksum. Do not import into active occupancy tables.
5. Align the poller implementation/source metadata to 600 seconds, then collect and verify cycles only after active runtime/database identity and health are proven.
6. Finish official venue/calendar/closure coverage, verify licensing and source freshness, and only then build a 48-hour experimental forecast after historical eligibility is established.
