# Deployment (single EC2 instance, systemd + nginx)

No Docker in the cloud: five uvicorn services run under systemd behind nginx, which
also serves the built React app. Docker Compose is for local development only.

```
Internet -> nginx :80/:443 -> /            static files (/var/www/just4park)
                         /api/users/       -> 127.0.0.1:8001 (prefix stripped)
                         /api/lots/        -> 127.0.0.1:8002
                         /api/marketplace/ -> 127.0.0.1:8003
                         /api/assistant/   -> 127.0.0.1:8004 (120s read timeout)
                         /api/appeals/     -> 127.0.0.1:8005 (11 MB uploads, 120s read timeout)
```

`just4park-appeals-purge.timer` runs daily and wipes uploaded ticket files past 90 days.
`just4park-occupancy-prune.timer` separately runs daily and removes occupancy snapshots
older than the 90-day forecast history window. It does not remove current lot records or
forecast aggregate rows. Check it with `systemctl list-timers just4park-occupancy-prune.timer`
and `journalctl -u just4park-occupancy-prune.service`.

Set
`APPEALS_FILE_KEY` (a Fernet key) in `/etc/just4park/env` before the first deploy; the appeals
service refuses to start without a valid one when `ENV != dev`.

## One-time EC2 setup (Ubuntu 24.04, user `ubuntu`)

0. **Instance size:** use at least a `t3.small` (2 GB RAM), or add a 2 GB swap file on smaller
   instances (`sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile
   && sudo swapon /swapfile`; add it to `/etc/fstab`). `npm ci && vite build` in deploy.sh
   runs out of memory on 1 GB machines.
1. **Security group:** inbound 22 (your IP / GitHub runners), 80 and 443.
2. **Packages**

   ```bash
   sudo apt update
   sudo apt install -y git rsync curl nginx python3.12 python3.12-venv \
     postgresql-16 postgresql-16-pgvector
   curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
   sudo apt install -y nodejs
   ```

3. **Database** (same instance; for RDS just point `DATABASE_URL` at it and enable the
   `vector` and `btree_gist` extensions there):

   ```bash
   sudo -u postgres psql <<'SQL'
   CREATE USER just4park WITH PASSWORD 'CHANGE_ME';
   CREATE DATABASE just4park OWNER just4park;
   \c just4park
   CREATE EXTENSION vector;
   CREATE EXTENSION btree_gist;
   SQL
   ```

4. **Code:**

   ```bash
   sudo mkdir -p /opt/just4park && sudo chown ubuntu:ubuntu /opt/just4park
   git clone --branch main1 <repo-url> /opt/just4park
   ```

5. **Environment file:**

   ```bash
   sudo mkdir -p /etc/just4park
   sudo cp /opt/just4park/deploy/env.example /etc/just4park/env
   sudo chown root:ubuntu /etc/just4park/env && sudo chmod 640 /etc/just4park/env
   sudo nano /etc/just4park/env   # fill in every CHANGE_ME and <domain>
   ```

   Set `PUBLIC_DOMAIN` to your domain, or `<ip-with-dashes>.sslip.io` if you have none.
   Env values must not contain unquoted spaces, `$`, `#` or `&` (deploy.sh sources the
   file), and a `DATABASE_URL` password with `@`, `/` or `:` must be URL-encoded.

   With `ENV=prod` the services refuse to start if `JWT_SECRET` is empty/the dev default
   or `INTERNAL_API_KEY` is empty, and the dev-login endpoint is disabled. `ENV` defaults to
   `prod` when unset; local development must set `ENV=dev` (see `.env.example`).
   `VOYAGE_API_KEY` is optional (blank = built-in hashing embedder); changing it changes the
   embeddings, so re-run the RAG indexer afterwards.
   In the Google Cloud console, add `https://<domain>/auth/callback` as an authorized
   redirect URI.

6. **First deploy** (builds the venv, migrates, builds the frontend, installs the units
   and nginx site, restarts everything, health-checks):

   ```bash
   bash /opt/just4park/scripts/deploy.sh
   ```

7. **Verify the GIS field names (before any demo):** the attribute names in `FIELD_MAP`
   (`services/public_lots_service/services/gis_client.py`) were written without access to the
   live layer and are **unverified**. Open
   `https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970?f=json`, compare its
   `fields` list with `FIELD_MAP` (lot id, name, status, day/night tariff) and the status
   labels in `STATUS_MAP`, and fix them if they differ. If they are wrong, ingestion finds
   no lots: `POST /v1/lots/ingest` then answers 502 `GIS_UNAVAILABLE` (and the Lambda fails
   and retries) instead of silently succeeding.

8. **Seed data and RAG index** (once, after the first deploy):

   ```bash
   cd /opt/just4park && set -a && source /etc/just4park/env && set +a
   .venv/bin/python -m scripts.seed_lots   # requires working GIS access; no sample fallback
                                           # fallback is refused unless ENV=dev
   .venv/bin/python -m services.ai_service.rag.indexer docs/rag
   ```

The units run as `ubuntu` (the owner of the checkout), and deploy.sh uses `sudo`, so the
deploy user needs passwordless sudo (the EC2 default).

## Owner-approved deployments (GitHub Actions)

`main1` is the sole stable release branch. The legacy `main1` staging branch and the old `main` are historical.
Merging to `main1` is not a deployment. After separate owner approval, start
`.github/workflows/cd.yml` manually via *Run workflow*, selecting `main1`, with
`EC2_DEPLOY_ENABLED=true`. The workflow requires a successful push CI run for that exact
`main1` commit and rejects other refs and stale commits. It invokes `scripts/deploy.sh <sha>`
over SSH; the server fetches and checks out the tested SHA. Before enabling deployment,
confirm the GitHub default branch is `main1` and review its branch protections and migrations.
Missing deployment credentials fail the workflow instead of silently skipping the deployment.
The SSH server key must match the independently verified known-hosts entry; the runner does
not trust an unverified network scan. `scripts/deploy.sh` alone remains an administrator command.

Add under *Settings > Secrets and variables > Actions*:

| Secret        | Value                                                        |
| ------------- | ------------------------------------------------------------ |
| `EC2_HOST`    | public DNS name or IP of the instance                        |
| `EC2_USER`    | `ubuntu`                                                     |
| `EC2_SSH_KEY` | private key (full PEM) whose public half is in `~/.ssh/authorized_keys` on the instance |
| `EC2_KNOWN_HOSTS` | verified OpenSSH known_hosts line(s) for the exact `EC2_HOST` hostname |

Before configuring the host-key entry, verify the server fingerprint through a trusted EC2
console or administrator channel. Do not trust an unauthenticated SSH key scan. A missing or
changed host key intentionally blocks deployment until an administrator verifies it.

A successful CD job verifies that the remote deployment command and service readiness checks
completed; it does not by itself verify OAuth, RAG, TLS, or all public user flows. Run the
application smoke checks separately. Never copy credential values into logs or PRs.

## HTTPS (required in production)

Prod cookies are `Secure` and Google OAuth rejects plain-http redirect URIs, so login
only works over HTTPS. deploy.sh renders the nginx site from `PUBLIC_DOMAIN`: HTTP-only
(plus the ACME webroot) until a certificate exists, then HTTPS with an http->https
redirect. Nothing edits nginx by hand, so deploys never undo it.

After the first deploy (DNS for `PUBLIC_DOMAIN` must point at the instance, port 80 open):

```bash
sudo apt install -y certbot
sudo certbot certonly --webroot -w /var/www/letsencrypt -d "$PUBLIC_DOMAIN" \
  --deploy-hook "systemctl reload nginx"
bash /opt/just4park/scripts/deploy.sh    # picks up the certificate and enables HTTPS
```

Renewal runs from certbot's systemd timer; nginx keeps serving the webroot, and the
deploy hook reloads nginx with the new certificate.

## Rollback

If a deployment causes issues, roll back to the previous commit:

```bash
# Find the previous commit from the deploy history
tail -5 /var/lib/just4park/deploy-history

# Roll back (skips database migrations to avoid accidental downgrades)
bash /opt/just4park/scripts/rollback.sh <previous-commit-sha>
```

The rollback script restores the previous frontend build from the backup kept by deploy.sh.
If the previous build is not available, it rebuilds from the rolled-back commit.

Database migrations are intentionally skipped during rollback. If the rolled-back code
requires an older schema, handle the migration manually after verifying compatibility.

## Deployment history

Each deploy and rollback appends a line to `/var/lib/just4park/deploy-history`:

```
2026-12-06T15:30:00Z  <deployed-sha>  <previous-sha>
2026-12-06T16:00:00Z  <rolled-back-sha>  ROLLBACK
```

## Operations

```bash
journalctl -u just4park-ai -f            # also: -user, -lots, -marketplace
systemctl status just4park-user
sudo nginx -t && sudo systemctl reload nginx
curl -s http://127.0.0.1:8001/health
```

## Cloud options for owner review

These designs describe proposed infrastructure. Pricing remains unverified.
The read-only AWS Price List request in `us-east-1` returned an expired-session
error. Use the selected region, expected traffic and storage with the
[AWS Pricing Calculator](https://calculator.aws/) after AWS access is restored.
No resources were created.

```mermaid
flowchart LR
    Client[Driver or host]
    Client --> MVP[Public nginx on one EC2 instance]
    MVP --> Local[FastAPI and PostgreSQL on encrypted EBS]

    Client --> Baseline[Public ALB and TLS]
    Baseline --> EC2[Private EC2 application instances]
    EC2 --> RDS[Private RDS PostgreSQL]

    Client --> CDN[CloudFront]
    CDN --> Static[Private S3 frontend bucket]
    CDN --> ALB[Public ALB and TLS]
    ALB --> ECS[Private ECS Fargate services]
    ECS --> DB[Private Multi-AZ RDS PostgreSQL]
    ECS -. Shared admission controls if needed .-> Cache[Private ElastiCache]
```

| Option | Boundary and deployment | Recovery and scaling | Monthly cost inputs |
| --- | --- | --- | --- |
| Low-cost MVP | nginx terminates TLS on one EC2 instance. Backend ports and PostgreSQL stay on loopback. Use the existing exact-commit systemd workflow. Store encrypted backups off-instance. | One failure domain. Replace the host from a documented image and restore data into an isolated database first. Validate memory under builds and CV stays at the edge. | EC2 instance hours, encrypted EBS and snapshot GB, public IPv4 hours, storage requests, egress, and logs. |
| Production baseline | ALB accepts HTTPS only. EC2 services and RDS sit in private subnets. Security groups restrict database ingress to the application. Separate deployment and runtime IAM roles, managed secrets and scrubbed CloudWatch logs. | Maintain a deployment target across failure domains and use RDS backups. Check PostgreSQL extensions and migration behavior before cutover. Scale EC2 only after measuring per-host workload. | EC2 instance hours across instances, RDS hours and storage, ALB hours and LCUs, IPv4, network egress, backup storage, CloudWatch and Secrets Manager. |
| Scalable | CloudFront serves frontend assets from private S3. ALB routes API requests to ECS Fargate services. RDS remains private. Provider admission uses a shared store if multi-instance verification warrants it. Keep raw CCTV at the edge. | Autoscale API services after measuring saturation. Isolate jobs that poll GIS and expire requests so worker retries and rolling deploys preserve idempotency. Restore PostgreSQL in a separate environment and check readiness before traffic changes. | Fargate vCPU and memory hours, Multi-AZ RDS and storage, ALB hours and LCUs, CloudFront requests and egress, S3, optional ElastiCache, networking, logs, backup storage and managed secrets. |

For a comparable estimate, use 730 hours per month and separate fixed resources
from requests, stored GB and transfer. Record the CPU architecture, number of
always-on replicas and expected workload. Account discounts, taxes, optional
inference and provider-specific costs require separate evidence and approval.

## Backup and restore acceptance

- Back up PostgreSQL with encryption and an off-instance copy in the MVP.
  A managed tier should use automated backups and point-in-time restore.
- Version encrypted object storage holding approved artifacts. Deletion and
  lifecycle rules must preserve ticket and occupancy retention policy.
- Keep the appeal document encryption key recoverable through an approved
  secret rotation and backup procedure. A database restore alone cannot
  decrypt past uploads after a key is lost.
- Verify restores in a separate database. Confirm the migration head,
  extensions, booking overlap constraint and user separation. Compare
  counts and exercise representative search, bookings and appeals reads.
- Proposed acceptance targets are one hour of data loss and four hours to
  restore the MVP. A production baseline should validate fifteen minutes of
  data loss and two hours to restore before accepting those commitments.
- Use the last compatible, successfully tested release for rollback. Verify
  that the deployed version can read any new booking states before moving
  traffic back. Measure recovery time and retain the restore evidence.
