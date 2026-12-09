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
