# AWS setup

## Local development workspace

On the owner's Mac, use only `/Users/alon/just4park` on branch `devloper`. Follow [AGENTS.md](../AGENTS.md). The old canonical checkout is not an AWS or Docker target. `main1` is the only approved release branch; `main-1` and `main` are historical. Deployment requires separate owner approval.

```bash
cd ~/just4park
git branch --show-current
docker compose ls
aws sts get-caller-identity --profile default
```

Host AWS login does not establish container authentication. Verify the credential source inside the active Compose service and use short-lived, least-privilege credentials through a local-only configuration. Do not copy the entire host AWS directory or login cache into containers, commit secrets, or reuse the old checkout's credential mounts. Keep routing and paid inference disabled until explicitly enabled and validated. See the README for the active local ports.

## GIS poller Lambda

Every 10 minutes EventBridge Scheduler invokes a small Lambda that calls
`POST /v1/lots/ingest` on public-lots-service. The ingest endpoint fetches the Tel Aviv
GIS layer, upserts the lots and writes fresh occupancy snapshots (the 10-minute staleness
window in the app relies on this cadence).

```
EventBridge Scheduler (rate(10 minutes)) -> Lambda gis_poller -> https://<domain>/api/lots/v1/lots/ingest
```

## 1. Package the Lambda

```bash
cd lambda/gis_poller
pip install -r requirements.txt -t package/
cp handler.py package/
(cd package && zip -r ../gis_poller.zip .)
```

## 2. Create the function

- Runtime: Python 3.12, handler `handler.handler`, timeout 30 s, memory 128 MB.
- Upload `gis_poller.zip`.
- Environment variables:
  - `INGEST_URL` = `https://<PUBLIC_DOMAIN>/api/lots/v1/lots/ingest`
  - `INTERNAL_API_KEY` = the same value as `INTERNAL_API_KEY` in the server's env file.
    (For anything beyond the MVP, keep it in Secrets Manager / SSM instead.)
- IAM: only the basic execution role (`AWSLambdaBasicExecutionRole`, CloudWatch Logs). The
  function touches no AWS resources, so it needs nothing else and no VPC.

## 3. Schedule it

EventBridge Scheduler -> create schedule: `rate(10 minutes)`, flexible time window off,
target = the Lambda, retry policy 2 attempts. The handler raises on any non-2xx response
or network error, so the invocation is marked failed and the retry policy applies.
Check CloudWatch Logs for the logged result (`GIS ingest ok: {...}`).

## Requirements on the server side

- The ingest endpoint must be reachable over **HTTPS from the internet**: nginx routes
  `/api/lots/` to public-lots-service (see `docs/deployment.md`; the Lambda is outside the VPC).
- The endpoint is protected only by the `X-Internal-Key` header, so HTTPS is mandatory and the
  key must be long and random.

## Future: SQS decoupling (not built)

The Lambda calls the ingest endpoint directly. If ingestion later becomes slow or needs
buffering, put an SQS queue between the two: the Lambda enqueues a "poll" message and a worker
in public-lots-service consumes it (adds an `sqs:SendMessage` permission to the Lambda role and
a dead-letter queue). Not needed at 1 call / 2 min.
