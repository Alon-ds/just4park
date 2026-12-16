#!/usr/bin/env bash
# Deploys Just4Park on the EC2 host. Idempotent; run as the deploy user (ubuntu)
# with passwordless sudo. See docs/deployment.md.
#
# Python deps are installed editable (`pip install -e .`): the services run from
# the /opt/just4park checkout, so a `git reset` is all it takes to update code.
#
# Usage: deploy.sh [COMMIT_SHA]   (default: origin/main-1; CD passes the SHA that CI tested)
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/just4park}"
ENV_FILE="${ENV_FILE:-/etc/just4park/env}"
WEB_ROOT="${WEB_ROOT:-/var/www/just4park}"
DEPLOY_RECORD="/var/lib/just4park/deploy-history"
SERVICES=(user lots marketplace ai appeals)
HEALTH_ENDPOINTS=(user:8001 lots:8002 marketplace:8003 ai:8004 appeals:8005)

log() { printf '==> %s\n' "$*"; }
die() { printf '!! %s\n' "$*" >&2; exit 1; }

TARGET="${1:-origin/main-1}"
if [ "$TARGET" != "origin/main-1" ] && ! [[ "$TARGET" =~ ^[0-9a-f]{40}$ ]]; then
  echo "Usage: deploy.sh [40-hex commit SHA]; got: $TARGET" >&2
  exit 2
fi

cd "$APP_DIR"

# --- Record previous commit for rollback ---
PREV_SHA="$(git rev-parse HEAD 2>/dev/null || echo none)"
log "Previous deployed commit: $PREV_SHA"

# --- Detect unexpected local modifications ---
if [ -n "$(git status --porcelain --untracked-files=no 2>/dev/null)" ]; then
  log "WARNING: tracked files modified on the deployment checkout"
  git status --short --untracked-files=no
  die "Refusing to deploy over local modifications. Inspect and resolve manually."
fi

# --- Update code ---
log "Updating code ($TARGET)"
git fetch --prune origin
git reset --hard "$TARGET"

# Verify we landed on the expected commit
ACTUAL="$(git rev-parse HEAD)"
if [ "$TARGET" != "origin/main-1" ] && [ "$ACTUAL" != "$TARGET" ]; then
  die "Expected HEAD=$TARGET but got $ACTUAL after reset"
fi

# --- Exclude worktrees and .claude from the working tree ---
git clean -fd .claude/worktrees 2>/dev/null || true

# --- Python environment ---
log "Python environment"
if [ ! -x .venv/bin/python ]; then
  python3.12 -m venv .venv
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -e .

# --- Database backup before migrations ---
log "Loading environment"
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

log "Database backup (pre-migration)"
BACKUP_DIR="/var/lib/just4park/backups"
sudo mkdir -p "$BACKUP_DIR"
BACKUP_FILE="$BACKUP_DIR/pre-deploy-$(date -u +%Y%m%dT%H%M%SZ)-${ACTUAL:0:12}.sql.gz"
if sudo -u postgres pg_dump just4park 2>/dev/null | gzip > "/tmp/just4park-deploy-backup.sql.gz"; then
  sudo mv "/tmp/just4park-deploy-backup.sql.gz" "$BACKUP_FILE"
  log "Backup saved: $BACKUP_FILE"
else
  log "WARNING: pg_dump failed; proceeding without backup (first deploy or remote DB)"
fi

log "Database migrations"
.venv/bin/alembic upgrade head
log "Schema compatibility check"
.venv/bin/python -m scripts.check_schema_compatibility

# --- Build frontend ---
log "Building frontend"
(
  cd frontend
  npm ci --no-audit --no-fund
  npm run build
)
sudo mkdir -p "$WEB_ROOT"
# Keep one backup of the previous frontend build for rollback
if sudo test -d "$WEB_ROOT" && sudo test -f "$WEB_ROOT/index.html"; then
  sudo rm -rf "${WEB_ROOT}.prev"
  sudo cp -a "$WEB_ROOT" "${WEB_ROOT}.prev"
fi
sudo rsync -a --delete frontend/dist/ "$WEB_ROOT"/

# --- Install systemd units ---
log "Installing systemd units"
for svc in "${SERVICES[@]}"; do
  sudo install -m 644 "deploy/systemd/just4park-$svc.service" /etc/systemd/system/
done
sudo install -m 644 deploy/systemd/just4park-appeals-purge.service /etc/systemd/system/
sudo install -m 644 deploy/systemd/just4park-appeals-purge.timer /etc/systemd/system/
sudo install -m 644 deploy/systemd/just4park-occupancy-prune.service /etc/systemd/system/
sudo install -m 644 deploy/systemd/just4park-occupancy-prune.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now just4park-appeals-purge.timer >/dev/null 2>&1
sudo systemctl enable --now just4park-occupancy-prune.timer >/dev/null 2>&1
for svc in "${SERVICES[@]}"; do
  sudo systemctl enable "just4park-$svc" >/dev/null 2>&1
  sudo systemctl restart "just4park-$svc"
done

# --- Configure nginx ---
log "Configuring nginx"
: "${PUBLIC_DOMAIN:?PUBLIC_DOMAIN must be set in $ENV_FILE}"
if ! [[ "$PUBLIC_DOMAIN" =~ ^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)+$ ]]; then
  echo "PUBLIC_DOMAIN is not a valid hostname: $PUBLIC_DOMAIN" >&2
  exit 1
fi
if sudo test -f "/etc/letsencrypt/live/$PUBLIC_DOMAIN/fullchain.pem"; then
  template=nginx/just4park.https.conf.template
  log "Certificate found for $PUBLIC_DOMAIN: serving HTTPS"
else
  template=nginx/just4park.http.conf.template
  log "No certificate for $PUBLIC_DOMAIN yet: serving HTTP only (see docs/deployment.md)"
fi
sudo mkdir -p /var/www/letsencrypt
sudo install -m 644 nginx/just4park-app.conf /etc/nginx/just4park-app.conf
sed "s/__DOMAIN__/$PUBLIC_DOMAIN/g" "$template" | sudo tee /etc/nginx/sites-available/just4park >/dev/null
sudo ln -sf /etc/nginx/sites-available/just4park /etc/nginx/sites-enabled/just4park
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx

# --- Health checks ---
log "Health checks"
failed=0
for entry in "${HEALTH_ENDPOINTS[@]}"; do
  name="${entry%%:*}"
  port="${entry##*:}"
  ok=0
  for _ in $(seq 1 15); do
    if curl -fsS "http://127.0.0.1:$port/health" >/dev/null 2>&1; then
      ok=1
      break
    fi
    sleep 2
  done
  if [ "$ok" -eq 1 ]; then
    log "$name (:$port) healthy"
  else
    log "$name (:$port) UNHEALTHY after 30s; see: journalctl -u just4park-$name -n 50"
    failed=1
  fi
done

# --- Frontend connectivity check ---
if command -v curl >/dev/null && [ -n "${PUBLIC_DOMAIN:-}" ]; then
  if curl -fsS --max-time 10 "http://127.0.0.1/" >/dev/null 2>&1; then
    log "Frontend reachable via nginx"
  else
    log "WARNING: frontend not reachable via nginx on localhost"
  fi
fi

if [ "$failed" -ne 0 ]; then
  log "DEPLOY FAILED: one or more services unhealthy"
  log "Previous commit was $PREV_SHA - to rollback: deploy.sh $PREV_SHA"
  exit 1
fi

# --- Record deployment ---
sudo mkdir -p "$(dirname "$DEPLOY_RECORD")"
printf '%s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$ACTUAL" "${PREV_SHA}" | sudo tee -a "$DEPLOY_RECORD" >/dev/null
log "Deploy complete ($ACTUAL)"
