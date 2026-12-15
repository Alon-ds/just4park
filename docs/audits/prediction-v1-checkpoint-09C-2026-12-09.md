# JUST4PARK — Checkpoint 09C
## Existing S3 storage and backup readiness

**Date:** 2026-12-09 (Asia/Jerusalem)
**Decision:** S3 host connectivity is verified. Full database transfer is **not authorized or run**. Backup readiness remains blocked on a TLS-only bucket policy and a suitable scoped AWS principal. No active database changes, migrations, service restarts, or deployments occurred.

## Workspace and concurrent work

- Checkout `/Users/alon/just4park`, branch `devloper`. HEAD was `1ffdc2e163633d8b73b431fcdc179b9291922efa` at initial inspection and advanced concurrently to `8f06c976d7a1077b90f5c52d73f171a1594d75d2` (`origin/devloper`) during this work.
- Appeals changes that were staged at initial inspection were committed concurrently in `1ffdc2e` and `8f06c97`. Four concurrent tariff files remain modified and were preserved without edits. Checkpoint additions are new files: `scripts/backup_postgres_to_s3.py`, `tests/scripts/test_backup_postgres_to_s3.py`, and this report. Nothing was committed by this task.
- Checkpoint 09B and `AGENTS.md` were reviewed. Active database migration, backend replacement, collector restart/replacement, production forecast activation, and deletion remain out of scope.

## Active database and restore capacity

- Active Compose project `just4park`; database container `just4park-postgres-1`; PostgreSQL 16.16; database `just4park`; Alembic revision `b7c9d1e4f602`.
- Read-only measurements: database size **16,276,503 bytes**; 145 public lots; 7,899 occupancy snapshots. `fetched_at` range `2026-12-08 22:29:19.998344+00` through `2026-12-09 13:45:06.351303+00` at the measurement time.
- Host volume had **9.9 GiB free** (228 GiB total, 95% used) at the latest check. PostgreSQL container data filesystem had **175,533,285,376 bytes free**. The measured database is about 16.3 MB, so a local disposable restore has ample measured capacity; restore has not yet been attempted.
- The root Compose database and active GIS poller remained running. No dump or migration was run against the active DB.

## S3 verification

AWS CLI host identity was `arn:aws:iam::228281126655:user/alon` in account `228281126655`; CLI version `2.42.5`. No credential values were printed.

| Check | `just4park-data-prod` | `just4park-backups-prod` |
|---|---|---|
| Region | `us-east-1` | `us-east-1` |
| Expected owner account | `head-bucket --expected-bucket-owner 228281126655` succeeded | Same check succeeded |
| Bucket Block Public Access | All four flags true | All four flags true |
| Account-level Block Public Access | Not configured (`NoSuchPublicAccessBlockConfiguration`) | Same account result |
| Default server-side encryption | SSE-S3 `AES256` | SSE-S3 `AES256` |
| Versioning | Enabled | Enabled |
| Object ownership | BucketOwnerEnforced | BucketOwnerEnforced |
| Bucket policy | No policy (`NoSuchBucketPolicy`) | No policy (`NoSuchBucketPolicy`) |
| TLS-only policy | **Not enforced by bucket policy** | **Not enforced by bucket policy** |

Both bucket ACL responses returned the same canonical owner ID. The `ExpectedBucketOwner` head checks against the STS account also succeeded. Bucket-level public access blocking is enabled; absence of a bucket policy means there is no explicit TLS deny rule. No bucket settings were changed.

The caller `alon` has `AdministratorAccess` attached through IAM group `students`, as well as a Bedrock deny policy. This is not least privilege for an application or controlled backup identity. CLI profile names present were `default`, `just4park`, and `just4park-agent`; no dedicated `just4park-backup` profile was found. No IAM policy was modified. Application runtime authentication from an isolated backend container was not tested; the required AWS secrets-management skill is not installed locally, so credentials were not reused or copied into a test container.

### Read/write smoke checks

Small text smoke objects were written and read back from each named bucket using HTTPS through the AWS CLI. Both had SHA-256 `8d7ac846b220968419dfd2e137b38f8493663e1d06ea914f183bd24cf837b3b6` and matched after readback:

- `s3://just4park-data-prod/connectivity-tests/just4park-20261209-141039.txt`
- `s3://just4park-backups-prod/connectivity-tests/just4park-20261209-141039.txt`

They were left in place; no delete marker or version deletion was created. These tiny smoke objects are not database backups.

## Streaming backup preparation

Added `scripts/backup_postgres_to_s3.py`. It is limited to container `just4park-postgres-1`, bucket `just4park-backups-prod`, and region `us-east-1`. It starts a repeatable-read, read-only exported snapshot inside PostgreSQL; records database identity, Alembic revision, representative counts and occupancy time bounds from that snapshot; runs custom-format `pg_dump` with that snapshot; streams chunks through multipart upload (no full local dump); computes SHA-256; downloads the exact returned object version and verifies bytes/hash; and writes a timestamped SSE-S3 JSON manifest containing the key, version ID, size, checksum, and timestamps. It aborts multipart upload if `pg_dump` exits unsuccessfully and refuses transfer without an explicit `--confirm-transfer` flag. It also fails closed if bucket owner, region, bucket BPA, ownership, versioning, encryption, or TLS-only policy checks fail.

**Exact proposed command, not run:**

```sh
cd /Users/alon/just4park
uv run python scripts/backup_postgres_to_s3.py --container just4park-postgres-1 --confirm-transfer
```

**Data scope:** full active PostgreSQL database `just4park` (all schemas and table data, including public lots and occupancy history), custom PostgreSQL format, omitting ownership and ACL restoration metadata. Measured database size was 16,276,503 bytes; compressed dump size will be measured during the stream.
**Destination:** `s3://just4park-backups-prod/postgresql/`, a unique UTC timestamp plus random suffix, with a corresponding `.manifest.json` object.
**Transfer status:** not run. The full database was not sent to S3. Current bucket configuration fails the script’s TLS-only policy check; the required `just4park-backup` profile has not been provisioned and current host identity is AdministratorAccess.

## Restore, migration, model, and archive status

- Restore and migration rehearsal against an S3 backup: **not run**, because the full backup transfer is gated above. Local capacity is sufficient based on measured DB size and free space.
- Prior expected migration graph from Checkpoint 09 remains active DB `b7c9d1e4f602` to `a7b8c9d0e1f2` through `c5d6e7f8a901` and `d6e7f8a901b2`. No active or isolated migration was run in this checkpoint.
- Existing V1 artifact SHA-256 remains `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`; model was not retrained or modified. Production release gate remains false.
- Historical S3 archive, durable export tracking, Parquet partitioning, historical backfill, and isolated backend S3 credentials have not been implemented or verified yet. No second collector was started. Active GIS poller remains unchanged.
- December 10 event-study plan remains frozen as documented in Checkpoint 09; no new outcomes were fabricated or penalties added.

## Tests

- `uv run pytest -q tests/prediction_service/test_s3_model_cache.py tests/scripts/test_backup_postgres_to_s3.py`: **7 passed**.
- Ruff passed for the changed Python implementation and tests.
- `docker compose config -q` passed; no service was recreated. New checkpoint files passed whitespace checks. No full regression suite was run.

## PRED status snapshot

| IDs | State |
|---|---|
| PRED-001–006 | Existing V1 artifact and research data preserved; no retraining. |
| PRED-007–009 | Model uploaded with verified SHA and startup cache code added; isolated S3 model loading/inference not verified. |
| PRED-010–012 | Active poller unchanged and lacks cycle identity; archive exporter and retry matrix remain unimplemented. |
| PRED-013–015 | Active DB remains at `b7c9d1e4f602`; local streaming backup helper prepared but full transfer, restore, and exact migration rehearsal remain gated. |
| PRED-016 | Prospective event study frozen; outcomes immature. |
| PRED-017 | Production release gate false; forecasts and persistent shadow worker remain disabled. |

## Next approval boundary

Before running the exact command above, the owner needs to authorize or arrange a bucket policy enforcing `aws:SecureTransport=false` denial on the named backup bucket. The one-time backup may then use the host AWS credential chain as requested; the application runtime must receive only separately scoped data/model permissions. After the policy check passes, obtain explicit owner approval to run the full database transfer. Restore and migration rehearsal will follow only in the disposable isolated environment; active migration remains separately gated.

## Live diagnostic continuation

The owner later supplied terminal evidence that Docker Boto3 reads S3 only when credentials are passed over stdin, while default credential discovery in `public-lots-service` raises `NoCredentialsError`. The host AWS CLI still has working access. Do not treat the stdin-assisted Docker check as proof that the runtime credential chain works.

The existing `scripts/refresh_aws_routing_credentials.py` selects the host profile (default `default`), checks host STS identity, exports process-format temporary credentials, verifies the exported identity, and atomically replaces `routing-process.json`. It refreshes credentials inside a 10-minute expiry window and requires at least two minutes of remaining lifetime. Exact effective container profile, config-file resolution, credential-process command, expiration and file readability were not confirmed because the required AWS secrets-management skill/tool is not available in this environment. No credential content was read or copied.

The protected model artifact was found at `/Users/alon/.just4park-backups/prediction-v3-checkpoint-06-staging/parking-v1-2026-12-09.json` (mode 600, 1,745,298 bytes). It was uploaded to `s3://just4park-data-prod/models/parking-availability-v1/1.0.0/parking-v1.json` as S3 version `fR2UYOY0dYeQy6iAjP5iUKLPudk.llhH`. The exact version downloaded and its SHA-256 matched `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`; `head-object` reported SSE-S3 `AES256` and matching checksum metadata. No model training or mutation occurred.

Optional startup cache support was added in `services/prediction_service/s3_model_cache.py`, gated by `S3_MODEL_STORAGE_ENABLED=false` by default, with atomic replacement and fallback only to a cache matching the configured SHA. The public-lots service startup preloads this model once; the existing Search V2 inference path still reads the local cache. A named `v1_model_cache` volume preserves the cache across container replacement. The model S3 code has unit coverage, but it has not been activated or verified in an isolated backend container. The model upload verifies host CLI access, not Boto3's container credential chain.

The one-time backup helper now permits the verified host AWS credential chain, consistent with the owner's instruction that the backup need not wait for backend credentials. The full database command remains gated by the missing TLS-only bucket policy and explicit owner approval. No full dump was transferred. GIS outbox archiving, Parquet export, two-cycle reconciliation, and live Search V2 verification remain unimplemented/unverified.

During this continuation, HEAD advanced concurrently from `8f06c976d7a1077b90f5c52d73f171a1594d75d2` to `ea14f9b612514e8f8353c5a2f48bbfd8581ff682`. A separate untracked file, `docs/audits/prediction-v1-checkpoint-10-cloud-data-migration-2026-12-09.md`, appeared in the shared checkout and was preserved untouched.

## Checkpoint 09C continuation — S3 integration prepared

**Date:** 2026-12-09 (Asia/Jerusalem). This continuation preserves the verified credential_process findings supplied by the owner; no credential investigation or secret-value inspection was repeated.

### Implemented locally (feature flags remain false)

- Added `services/shared/aws_s3_session.py`: a dedicated Boto3 session points at `AWS_S3_CONFIG_FILE=/run/j4p-aws/routing-config`, `AWS_S3_CREDENTIALS_FILE=/dev/null`, and the configured profile. It removes environment credentials only from the private Botocore resolver and does not mutate process-wide AWS variables, preserving the separate Location authentication path. Safe status reports provider, availability and expiration only.
- Added tests using a temporary dummy `credential_process`; provider resolves to `custom-process`, expiration triggers refresh, and process-wide AWS environment remains unchanged. This proves adapter behavior with a fake process, not live container refresh after rotation.
- Added a PostgreSQL transaction outbox migration, durable GIS batch payloads attached to the existing collector ingest transaction, deterministic gzip JSON and Zstandard Parquet output, cycle-based idempotency, S3 object version tracking, SHA-256 metadata and exact-version readback checks, retry backoff, watermark, and protected `/internal/diagnostics/s3` readiness output. Existing `scripts/poll_gis.py` remains the sole collector, passes cycle identity, and enforces 600 seconds.
- Added startup-only optional model retrieval into an atomic, mode-0600 local cache, pinned to the existing V1 SHA-256 and optional S3 version ID; model loading is startup-only. Added persistent Compose cache volume. The features are disabled unless explicitly enabled.
- Added diagnostics for safe credential provider, S3 status, archive counts/reconciliation, collector interval, model source/version/checksum, backup status, and production prediction gate. Backup fields remain `not_verified` until a real backup and isolated restore are completed.
- Historical inventory work remains separate: Checkpoint 10 records the prior verified local files and provenance. No historical datasets were uploaded by this continuation.

### Validation completed

- `uv run pytest -q tests/test_aws_s3_session.py tests/public_lots_service/test_gis_s3_archive.py tests/prediction_service/test_s3_model_cache.py tests/scripts/test_backup_postgres_to_s3.py`: **11 passed** (FastAPI lifecycle deprecation warnings only).
- Ruff on the changed Python code: passed.
- `docker compose config -q`: passed.
- Active database read-only Alembic revision is `b7c9d1e4f602`. `uv run alembic heads` returns `f4c2a1d9e870`; history shows a linear path from `b7c9d1e4f602` through existing revisions to the new archive migration. No migration was applied.
- Active service/poller were not restarted. The currently running public-lots container predates these source edits. Runtime diagnostics and two live cycles therefore remain unverified.
- Production prediction release gate remains false. No deployment, commit, push or active DB write occurred.

### Still unproven / gated

1. Owner-provided terminal evidence establishes process-specific Boto3 `custom-process` and HTTP 200 GetObject for a test object. This implementation has **not** been exercised in the live service after rotation; container read/write IAM scope and file permissions still need runtime verification.
2. No real GIS observations have appeared in S3; two consecutive cycles and local/S3 reconciliation are unverified. The active DB migration and service image update are prerequisites to activation and were intentionally not performed.
3. Model S3 download/cache/inference and Search V2/frontend integration have unit coverage only; no live Search V2 request was performed against the S3-loaded model.
4. Historical analytics artifacts were not backfilled; Checkpoint 10 is a historical inventory, not proof of upload. Preserve all local originals.
5. Full PostgreSQL backup and isolated restore were not run. The script still fails closed on the missing TLS-only bucket policy and requires `--confirm-transfer`; full active DB transfer requires separate owner approval.
6. Exact activation after applicable approvals: first provision the data-bucket principal limited to required model/archive prefixes and add the TLS-only bucket policy; independently grant the container only the required profile/config mount readability. Review and authorize the active migration, then deploy/restart the controlled `devloper` Compose project only with applicable approval. Set `S3_DATA_BUCKET=just4park-data-prod`, `S3_ARCHIVE_ENABLED=true`, and/or `S3_MODEL_STORAGE_ENABLED=true` only for the approved isolated activation. Call protected `GET /internal/diagnostics/s3`, observe two full 600-second cycles, then reconcile archived cycle/record/snapshot counts against PostgreSQL before considering broader activation. Keep `PREDICTION_RELEASE_GATE_PASSED=false`.

No secrets, credentials, or model contents were added to Git. Small prior connectivity test objects and the previously verified model artifact remain as documented above.

## Checkpoint 09C capacity and restore update

**Date:** 2026-12-09 (Asia/Jerusalem). This update incorporates the owner's newly supplied capacity/authentication results and a fresh read-only verification. No active service restart, active DB migration, Docker cleanup, S3 write, deployment, or branch switch occurred.

### Capacity and live database scope

- Active root Compose PostgreSQL: `just4park-postgres-1`, image `pgvector/pgvector:pg16`, database `just4park`, PostgreSQL 16.16. The image already exists (669,475,697 bytes).
- Docker reports images 22.02 GB, volumes 5.709 GB, build cache 24.71 GB (13.69 GB reclaimable); no image, volume, cache, or container was removed. Docker's PostgreSQL data filesystem has about 164 GiB free. Host free space was 8.7 GiB at the first fresh check and 8.6 GiB after creating the small protected dump. The earlier 9.9 GiB measurement has shifted but does not block this 3.74 MB compressed archive or a no-port restore.
- Live database size rounds to 16 MB. A single read-only snapshot measured 145 public lots, 8,463 occupancy snapshots, `fetched_at` bounds `2026-12-08T22:29:19.998344Z` to `2026-12-09T14:45:50.158132Z`, and Alembic revision `b7c9d1e4f602`.
- Schema-name inspection identified sensitive application areas (`users`, `appeals`, `appeal_drafts`, `appeal_documents`, `bookings`, `payments`, `trips`, `saved_locations`, `routines`, `quotes`, `listings`, and `parking_operators`). No row contents were queried. The entire DB dump therefore remains sensitive and requires explicit transfer authorization.

### Local consistent backup and isolated restore

Created a local protected custom-format backup from one PostgreSQL exported repeatable-read, read-only snapshot. The session supplied both the pg_dump snapshot and backup metadata/counts.

- Local dump: `/Users/alon/.just4park-backups/checkpoint-09c-20261209/just4park-consistent-20261209T145000Z.dump`
- Size: **3,735,464 bytes**
- SHA-256: **`820e5d4071e19486755c426e41bd587de7b63fa9566bfba52d0cbea36835dcfd`**
- Permissions: mode `0600`; parent directory mode `0700`.
- Local manifest: `/Users/alon/.just4park-backups/checkpoint-09c-20261209/just4park-consistent-20261209T145000Z.dump.manifest.json`, mode `0600`. It records snapshot counts/range, checksum, size, and that S3 transfer is pending. S3 key/version fields are null because upload was not authorized and bucket policy requirements are unmet.
- `pg_restore --list` accepted the archive: 179 TOC entries, custom format, gzip compression, PostgreSQL 16.16.
- Restored that exact dump in existing image `pgvector/pgvector:pg16` to disposable container `just4park-restore-rehearsal-20261209`, configured `--network none` with **no published ports**. It restored successfully. Counts and revision matched the source snapshot: `b7c9d1e4f602`, 145 lots, 8,463 snapshots, same fetched-at bounds. Sensitive-table counts were 9 users, 3 appeals, 0 bookings and 0 payments; contents were not read.
- The first migration application command exposed an already-created `f4` table in the disposable clone; it was rejected as a failed rehearsal attempt. The clone was restored again from the verified dump. Then migration operations for the complete pending chain (`c5d6e7f8a901`, `d6e7f8a901b2`, `a7b8c9d0e1f2`, `f4c2a1d9e870`) were rendered with PostgreSQL dialect and applied only to the isolated clone. The schema reached `f4c2a1d9e870`; all 145 lots and 8,463 historical observations remained. Final table count was 32 including schemas; the new outbox was empty. This is an isolated SQL-operation rehearsal, not a call to guarded Alembic against the active DB. No active migration ran.

### S3 state reconciled from full bucket listings

The new claim that both buckets contain connectivity objects only does not match the current S3 listing. The full data-bucket `list-objects-v2` response contained 51 current objects (the response was complete; fewer than 1,000 keys), across connectivity-tests 2, context 8, evaluation 4, forecasts 9, historical 4, manifests 2, models 4, processed 1, raw 6, reports 5, tests 1, and training 5. No object was deleted or changed.

- `historical/` already has four checksummed observation archives, including the 90,334-row `occupancy_live.csv.gz` (534,723 bytes), Dec 8 table-only extract (264,661 bytes), pre-poller snapshot extract (31,409 bytes), and active occupancy delta (29,572 bytes). The local migration manifest marks these as `verified_uploaded`; preserve local sources. Their provenance/limitations remain documented in `docs/audits/s3-data-migration-manifest.csv` and Checkpoint 10.
- `models/parking-availability-v1/1.0.0/parking-v1.json` already exists at 1,745,298 bytes with S3 VersionId `fR2UYOY0dYeQy6iAjP5iUKLPudk.llhH`, SSE-S3, and the expected SHA-256 from Checkpoint 09C. Three experimental model objects also exist; they are not substituted for V1.
- Prefix checks found **zero** continuous cycle archive objects under `analytics/gis/` and **zero** under `raw/gis/year=`, so periodic archive evidence remains absent.
- Backup bucket currently contains one 42-byte connectivity-test object and zero objects under `postgresql/`; no backup object key, S3 checksum, or S3 version exists.
- Backup bucket read-only configuration: `us-east-1`, all four bucket Block Public Access settings true, BucketOwnerEnforced, default SSE-S3 `AES256`. `get-bucket-versioning` returned no enabled status (versioning is not enabled), and `get-bucket-policy` returned `NoSuchBucketPolicy`, so TLS-only transport is not enforced. This fails the backup helper's safety preflight. Host access is verified by the supplied owner results and current successful read-only listing; prior identity is `arn:aws:iam::228281126655:user/alon`, which has AdministratorAccess, not a suitable least-privilege application principal.

### Implementation and remaining blockers

- Credential integration, GIS transactional outbox/archive worker, startup model cache, and protected diagnostics are implemented locally, with feature flags disabled by default. The owner has separately verified Docker Boto3 read/write through `credential_process`; no live credential rotation was repeated in this update.
- Focused code validation from the preceding continuation remains 11 tests passed, Ruff passed, and Compose config passed. Those tests do not establish a live archive cycle or live Search V2 inference.
- No archive cycle has been observed in S3, two consecutive 600-second cycles and reconciliation remain unverified, and the active DB has not received the outbox migration. Service image replacement is also still pending applicable authorization.
- Historical source inventory and multiple uploads already exist; do not re-upload or overwrite them without checksum reconciliation. Further protected research-artifact inventory may still be incomplete.
- The V1 artifact upload is already checksum-verified, but startup S3 cache loading and actual Search V2/frontend integration remain unverified in the running service.
- The full active database S3 transfer remains blocked by (a) no explicit owner approval to transfer this sensitive whole database, (b) backup bucket versioning disabled, and (c) missing TLS-only bucket policy. Therefore required S3 backup key, object size, S3 checksum, VersionId, and manifest are **not applicable yet**. Local backup and restore are verified; S3 backup/restore is not.
- Production prediction gate remains false. Docker images, volumes, containers, cache, and historical sources were preserved.
