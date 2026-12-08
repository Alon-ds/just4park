# Canonical AWS routing - permanent runtime configuration

Date: 2026-12-08
Scope: local V45 canonical runtime that serves the website on
`http://127.0.0.1:5199/`.

## Why this exists

On 2026-12-08 the active V45 public-lots container
(`j4p-canonical-public-lots-6b506f23-v45`) was recreated by an ad-hoc
`docker run` that did not pass any AWS routing configuration. Live
symptoms:

- `SEARCH_V2_ROUTING_ENABLED=False`
- `AWS_LOCATION_API_KEY_FILE` unset
- No `/run/aws` mount; key file not present in the container
- Real routing requests returned `AWS_CREDENTIALS_MISSING`
- All six `/health` endpoints still returned 200 - a passing health check
  is NOT enough to call a release healthy

The previous recovered container on port 8002 had the key mount and
served real Amazon Location routes; the website on port 5199 was proxied
to 18102 and saw the broken state.

## Permanent configuration

The committed launcher `scripts/canonical_runtime_up.sh` recreates the
six canonical containers deterministically. Public-lots is launched
with the AWS routing configuration below; the other services are not,
to keep least privilege.

| Setting | Value | Scope |
|---|---|---|
| `AWS_REGION` | `us-east-1` | public-lots only |
| `AWS_LOCATION_API_KEY_FILE` | `/run/aws/location-api-key` | public-lots only |
| `SEARCH_V2_ROUTING_ENABLED` | `true` | public-lots only |
| `SEARCH_V2_ROUTE_CALLS_PER_DAY` | `2000` | public-lots only |
| Mount | `${HOME}/.aws/just4park-routing:/run/aws:ro` | public-lots only |
| Restart policy | `unless-stopped` | all six services |

The credential directory is bind-mounted read-only. The API key itself
is never read, logged or passed through environment variables by the
launcher. Rotation is done by replacing the file on the host; the
public-lots container picks up the new contents without a restart (see
`services/public_lots_service/services/routing_policy.py::_read_api_key`).

## Release gate

`scripts/canonical_release_gate.sh` verifies the running stack is fit to
serve. Checks:

1. `SEARCH_V2_ROUTING_ENABLED=true` and `AWS_LOCATION_API_KEY_FILE`
   points at a readable file inside the public-lots container.
2. Frontend proxy `http://127.0.0.1:5199/api/lots/health` returns 200.
3. `POST /api/lots/v1/navigation/driving-eta` via the frontend proxy
   returns `source: amazon_location_routes` and a positive
   `duration_seconds`.
4. `POST /api/lots/v1/navigation/walking-eta` returns a positive
   `duration_seconds`.

Any new canonical release must pass this gate before the owner is asked
to approve activation. A `/health` 200 by itself is not enough.

## Audit of other V45 services (2026-12-08)

| Service | AWS/Bedrock config | Action |
|---|---|---|
| user | none required | no change |
| public-lots | routing fixed by this change | configured by launcher |
| marketplace | none required | no change |
| ai | `ANTHROPIC_API_KEY` empty; this service is currently inactive on the active page | out of scope; flagged for the AI service owner (separate PR) |
| appeals | Bedrock extraction is behind feature flags; not wired to the shared credentials mount today | out of scope; a Bedrock enablement PR should decide whether to reuse this mount or provide a service-specific IAM role |
| cv | none required | no change |

This change deliberately does NOT inject the same AWS credentials into
ai or appeals: they have different threat and cost profiles and must be
enabled through their own owner-approved change.

## Rollback

`scripts/canonical_runtime_rollback.sh <REVISION>` renames the preserved
`j4p-rollback-*-pre-aws` records back to the canonical names and starts
them. No database, volume or credential is ever deleted.

## Local acceptance evidence (immediate hotfix on 2026-12-08)

The V45 public-lots container was recreated manually with the exact
configuration above (no script yet). Evidence:

```
$ curl http://127.0.0.1:18102/health
{"status":"ok","service":"public-lots-service","db":"up"}

$ docker exec j4p-canonical-public-lots-6b506f23-v45 sh -c \
    'echo $SEARCH_V2_ROUTING_ENABLED; echo $AWS_LOCATION_API_KEY_FILE'
true
/run/aws/location-api-key

$ curl -X POST http://127.0.0.1:5199/api/lots/v1/navigation/driving-eta \
    -H "Authorization: Bearer <driver JWT>" \
    -d '{"origin":{"lat":32.0853,"lon":34.7818},
         "destination":{"lat":32.0639,"lon":34.7636}}'
{"departure_at":"2026-12-08T11:07:00.735648Z",
 "arrival_at":"2026-12-08T11:19:31.735648Z",
 "duration_seconds":751,
 "source":"amazon_location_routes"}
```

The previous container is preserved as
`j4p-rollback-public-lots-6b506f23-v45-pre-aws` for recovery.
