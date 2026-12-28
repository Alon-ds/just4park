# Just4Park

Smart-parking platform for Tel Aviv . Production/EC2 deployment is intentionally out of scope for now (removed;
recoverable from git history). See [docs/aws-setup.md](docs/aws-setup.md) for the AWS setup.

## Active local workspace

The owner's sole active development checkout is `/Users/alon/just4park` (`~/just4park`), on branch `devloper`. Open this folder in the IDE and run all local commands, Docker Compose, AWS integration, frontend and tests from this checkout. Other developers can use their own checkout paths.

The old `just4park-canonical-5199` checkout and `integration/canonical-5199` branch are historical only, not active runtime or development targets. Do not start, modify, sync or delete them as part of ordinary development. Preserve historical evidence.

Default local frontend: http://localhost:5173; backend services: ports 8001–8006; PostgreSQL: host port 5433. Check the active Compose project and working directory before restarting services. Do not stop unrelated containers or delete volumes.

### Local RDS development runtime

The controlled RDS runtime uses the untracked, owner-local `compose.rds.yml` overlay together with the normal root Compose files and the existing private AWS/Location overrides. Its credentials and RDS CA bundle are mounted read-only from `/Users/alon/.just4park-secrets`; do not commit those files. Start/recreate only after verifying the current checkout, Compose project and overlays:

```bash
docker compose -f docker-compose.yml -f docker-compose.override.yml -f compose.rds.yml up -d --build
```

The overlay removes application dependencies on the local PostgreSQL service while preserving its container and volume for rollback. See [the RDS migration audit](docs/audits/rds-migration-2026-12-10.md) for verified database identity, migration evidence, runtime status, security blocker and rollback steps. This local development cutover is not a production deployment.

## Running locally / demo

### Frontend dependency recovery

The frontend Compose service mounts `frontend_node_modules` at `/app/node_modules`. Its startup entrypoint compares a SHA-256 checksum of `frontend/package-lock.json` with the checksum stored in that volume and runs `npm ci` only when the lockfile changes or a required dependency is missing.

After changing frontend dependencies, run:

```bash
docker compose stop frontend
docker compose run --rm --no-deps frontend npm ci
docker compose up -d --force-recreate frontend
```

Verify the dependency and Vite runtime:

```bash
docker compose exec frontend node -p 'require("maplibre-gl/package.json").version'
curl -I http://127.0.0.1:5199/
```

Do not use `docker compose down -v`; the named frontend dependency volume is preserved.

```bash
cd ~/just4park                            # owner's active checkout
git branch --show-current                 # must be devloper
test -f .env || cp .env.example .env                      # sets ENV=dev (enables /auth/dev-login)
docker compose up -d postgres             # or use a local Postgres 16 with pgvector + btree_gist
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed_lots     # public lots and snapshots from live GIS only
.venv/bin/python -m scripts.seed_demo     # demo users, listings, bookings, routines (idempotent)
.venv/bin/python -m services.ai_service.rag.indexer docs/rag   # RAG index (hashing embedder; set VOYAGE_API_KEY for Voyage embeddings)

# one terminal each (or `docker compose up`)
.venv/bin/uvicorn services.user_service.main:app --port 8001
.venv/bin/uvicorn services.public_lots_service.main:app --port 8002
.venv/bin/uvicorn services.marketplace_service.main:app --port 8003
.venv/bin/uvicorn services.ai_service.main:app --port 8004
.venv/bin/uvicorn services.appeals_service.main:app --port 8005

cd frontend && npm install && npm run dev  # http://localhost:5173
```

`ENV` defaults to `prod` (fail closed): without `ENV=dev` in `.env` the services refuse to start
with the dev JWT secret, and `/auth/dev-login` is disabled.

### Local Amazon Location routing

The optional routing setup uses the host AWS CLI `default` profile to refresh a private
`credential_process` file. Install the per-user macOS refresh agent once, then use the
routing startup command whenever the public-lots service needs recreation:

```bash
bash scripts/install_aws_routing_launch_agent.sh
bash scripts/aws_routing_up.sh
```

The agent checks every five minutes and refreshes before temporary credentials expire. It
validates the exported credentials with STS against the host profile, writes atomically with
mode `0600`, and uses bounded retry backoff when the upstream login session cannot refresh.
After restoring that AWS CLI session, a one-time refresh can bypass the saved backoff with
`python3 scripts/refresh_aws_routing_credentials.py --force`. The startup command verifies the
active PostgreSQL identity and required schema, then builds the committed `HEAD` revision and
recreates only `public-lots-service`; it excludes uncommitted parallel edits and does not
restart dependencies or run migrations. Routing files and the Amazon Location API key remain
outside Git.

Demo logins (dev-login, no Google needed): `driver@demo.just4park` (has routines),
`host@demo.just4park` (owns 3 listings), `both@demo.just4park` (driver and host, owns 2 listings).

## Development branch and promotion

**`main-1` (with a hyphen) is the owner's primary website/release branch and the sole release promotion target.** The active development branch is `devloper`. The distinct `main1` (without a hyphen), legacy `main`, and earlier integration/agent branches are historical; preserve them but do not use them for release or deployment. Do not create or rename branches to resolve spelling differences. GitHub's current default-branch setting was verified as `main1` on 2026-12-09; an administrator must change it to `main-1`. PR #115 already targets `main-1`. The live hosting branch must be verified separately in AWS before any production deployment.


The active development branch is `devloper`. Make Just4Park development changes
on this branch; do not create additional feature, fix, or integration branches.
Keep changes focused and coordinate shared work through GitHub issue [#59](https://github.com/Alon-ds/just4park/issues/59).

Start or refresh the development checkout with:

```bash
cd ~/just4park
git fetch origin
git remote set-head origin -a
git --no-pager branch -vv
git status --short
# Only when local changes are safely preserved and the checkout is ready:
git switch devloper
git pull --ff-only origin devloper
git log -1 --oneline
```

For local AWS access, first verify the working host profile with `aws sts get-caller-identity --profile default`. The host profile is not automatically available inside Docker. Configure an explicitly authorized local-only credential source for the services that need AWS, then verify STS and routing from the running container. Never commit credentials, login caches or session tokens; do not reuse old checkout-specific mounts or assume the profile named `just4park` is valid. Keep routing and paid extraction opt-in.

### Local Git safety and AWS collection priority

Do not discard uncommitted changes, use `git reset --hard`, force-push, or delete branches/worktrees. If a Git listing opens a pager, press `q` to exit. If the checkout is dirty or branches diverge, coordinate with the active developer before updating the working tree.

For an expired AWS CLI login, reauthenticate locally and inspect existing resources before creating anything:

```bash
cd /Users/alon/just4park
export AWS_PROFILE=default
export AWS_REGION=us-east-1
export AWS_PAGER=""
aws login --profile default
aws sts get-caller-identity
aws ec2 describe-instances --output table
aws lambda list-functions --output table
aws scheduler list-schedules --output table
aws s3 ls
```

These inventory commands do not provision resources. Never share credential values or session tokens.

**Near-term priority (through Friday, 2026-12-11 evening, Israel time):** activate continuous real GIS data collection on existing AWS infrastructure, independent of the owner's Mac. The current local collector uses a 600-second interval; evaluate the proposed two-minute cloud interval against source freshness, permission and cost before activation. Verify successful consecutive collection cycles and durable storage. Preserve existing observations, distinguish source timestamps from retrieval timestamps, and retain provenance and missingness. Develop the 90-day synthetic research dataset separately from real observations; do not treat synthetic data as real production-validation evidence. Do not enable production forecasts or deploy the full site merely to collect data. Cloud collection is not confirmed active until runtime evidence is available.

Run the relevant tests and checks before pushing changes to `devloper`. The owner
reviews and tests the development branch, then promotes it to `main-1` when ready.
Open release PRs with base `main-1` and compare `devloper`. Verify the exact-head CI and integration checks before promotion; keep `devloper` after merge. Agents must not merge to `main-1` or deploy without the owner's explicit approval. No force pushes. If branches diverge, reconcile the differences on `devloper` before promotion.
The [release handoff](docs/engineering/release-readiness-2026-12-04.md) remains
historical acceptance evidence; it does not define a second active development
branch.

Host-approved requests, historical forecasts, assistant inference and external
ticket extraction require explicit configuration. The example environment keeps
these gates closed. For an approved disposable acceptance stack, enable
`MARKETPLACE_REQUEST_BOOKING_ENABLED` only when running the host flow. Set
`VITE_REQUEST_BOOKING_ENABLED=true` on the frontend dev server or build to expose
the request option in that stack. Paid inference requires the corresponding assistant or extraction provider opt-in.

## Gate camera demo (cv-edge-service)

A camera at a lot's gate counts cars crossing a virtual line with YOLO: a car entering takes a
spot, a car leaving frees one. For the MVP a video file stands in for the camera. Design:
[docs/superpowers/specs/2026-11-29-cv-gate-occupancy-design.md](docs/superpowers/specs/2026-11-29-cv-gate-occupancy-design.md).

```bash
.venv/bin/pip install -e '.[dev,cv]'      # ultralytics + torch (CPU is fine)
.venv/bin/python -m scripts.fetch_cv_sample   # demo clip (CC BY 4.0) -> data/cv_sample/
.venv/bin/uvicorn services.cv_edge_service.main:app --port 8006 --workers 1
```

or `docker compose up cv-edge-service` (Dockerfile.cv bakes in the weights and the clip). Then,
logged in as a host, open **Gate camera** (`/host/camera`): pick a lot, set its capacity and turn
counting on, choose the sample (or upload a video), draw the gate line on the first frame, and
press **Run demo**. The free-spot count, the processed frame and the event log update live, and
the lot's card in search shows the camera count. The YOLO weights (`yolov8n.pt`) are
downloaded by ultralytics on first use. Note that ultralytics is AGPL-3.0 licensed.

Tests: `.venv/bin/pytest -q` (needs Postgres at `TEST_DATABASE_URL`, default
`just4park_test`). End-to-end flows live in `tests/integration/` (marker `integration`).

## Parking-ticket appeals

`/appeals` in the app: upload a photo or PDF of a ticket, enter or review the ticket fields
(uncertain extracted fields are marked), pick a ground and describe what happened, then edit and approve the
letter. **Just4Park never submits for you.** After approval you download an autofill file and run,
on your own computer:

```bash
pip install playwright && playwright install chromium   # once
python scripts/appeal_autofill.py appeal-<id>.json
```

A normal browser window opens on the demo form (or the real Tel Aviv page), fills what it can by
field label, shows a side panel with every value to copy, and never presses "send". You read the
form, tick the declarations and press send yourself, then enter the confirmation number back in
Just4Park. Rules live in `services/appeals_service/rules/*.md` (sample content, verify before use).
Ticket files are encrypted at rest (`APPEALS_FILE_KEY`) and purged after 90 days
(`python -m scripts.purge_appeal_files`, a daily systemd timer in production).

<!-- just4park-aws-connect:start -->
## AWS connectivity — local development

Use `scripts/aws-connect.sh` to diagnose local AWS/Docker connectivity (including RDS, service health, and AWS SDK access).

Prerequisites: Python 3, AWS CLI with access to the development AWS account, Docker Desktop / Docker Compose, and the existing just4park local services. Run the commands from the repository root unless otherwise specified.

```bash
# Read-only diagnostics (default)
./scripts/aws-connect.sh

# Repair RDS ingress for the current public IPv4, if necessary
./scripts/aws-connect.sh --update-ip

# Optional live AWS Location route request (may incur charges)
./scripts/aws-connect.sh --route-test

# Combined repair and optional live route check
./scripts/aws-connect.sh --update-ip --route-test

# Optional explicit S3 archive bucket (HEAD only)
./scripts/aws-connect.sh --s3-bucket YOUR_BUCKET_NAME
```

If the login page loads but login fails with a database connection timeout after changing Wi-Fi/network, run `./scripts/aws-connect.sh --update-ip`. The script verifies the expected development AWS account, RDS instance and security group before adding only the current IPv4 `/32` on TCP 5432. It does not delete old rules, restart containers, change Git branches, or modify database records. Review obsolete ingress rules separately; never open PostgreSQL to `0.0.0.0/0`.

You can run the script from another directory using its absolute path and, if needed, `--project /path/to/just4park`. Its current default project directory is `/Users/alon/just4park`.

Exit codes: `0` = all executed checks passed; `1` = failures; `2` = warnings without failures. S3 HEAD checks access only, not writes; service health checks do not prove login, GIS ingestion, or business flows. Run a real login and the relevant integration tests after recovery. Live Location testing is opt-in. This tool is for local development, not production networking; production RDS should use private network access.
<!-- just4park-aws-connect:end -->
