# Just4Park

Smart-parking platform for Tel Aviv (MVP). See [docs/deployment.md](docs/deployment.md) for
production deployment and [docs/aws-setup.md](docs/aws-setup.md) for the AWS setup.

## Active local workspace

The owner's sole active development checkout is `/Users/alon/just4park` (`~/just4park`), on branch `devloper`. Open this folder in the IDE and run all local commands, Docker Compose, AWS integration, frontend and tests from this checkout. Other developers can use their own checkout paths.

The old `just4park-canonical-5199` checkout and `integration/canonical-5199` branch are historical only, not active runtime or development targets. Do not start, modify, sync or delete them as part of ordinary development. Preserve historical evidence.

Default local frontend: http://localhost:5173; backend services: ports 8001–8006; PostgreSQL: host port 5433. Check the active Compose project and working directory before restarting services. Do not stop unrelated containers or delete volumes.

## Running locally / demo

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

Demo logins (dev-login, no Google needed): `driver@demo.just4park` (has routines),
`host@demo.just4park` (owns 3 listings), `both@demo.just4park` (driver and host, owns 2 listings).

## Development branch and promotion

The active development branch is `devloper`. Make Just4Park development changes
on this branch; do not create additional feature, fix, or integration branches.
Keep changes focused and coordinate shared work through GitHub issue [#59](https://github.com/Alon-ds/just4park/issues/59).

Start or refresh the development checkout with:

```bash
cd ~/just4park
git switch devloper
git pull --ff-only origin devloper
git status --short
```

For local AWS access, first verify the working host profile with `aws sts get-caller-identity --profile default`. The host profile is not automatically available inside Docker. Configure an explicitly authorized local-only credential source for the services that need AWS, then verify STS and routing from the running container. Never commit credentials, login caches or session tokens; do not reuse old checkout-specific mounts or assume the profile named `just4park` is valid. Keep routing and paid extraction opt-in.

Run the relevant tests and checks before pushing changes to `devloper`. The owner
reviews and tests the development branch, then promotes it to `main` when ready.
Agents must not merge to `main` or deploy without the owner's explicit approval.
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
