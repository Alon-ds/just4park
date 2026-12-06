#!/usr/bin/env bash
# Roll back to a previous deployment. Does NOT downgrade the database.
#
# Usage: rollback.sh <COMMIT_SHA>
#
# This re-deploys a known-good commit. It skips alembic migrations to avoid
# accidental downgrades. If the rollback target needs an older schema, handle
# the migration manually.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/just4park}"
ENV_FILE="${ENV_FILE:-/etc/just4park/env}"
WEB_ROOT="${WEB_ROOT:-/var/www/just4park}"
SERVICES=(user lots marketplace ai appeals)
HEALTH_ENDPOINTS=(user:8001 lots:8002 marketplace:8003 ai:8004 appeals:8005)

log() { printf '==> %s\n' "$*"; }
die() { printf '!! %s\n' "$*" >&2; exit 1; }

TARGET="${1:?Usage: rollback.sh <40-hex commit SHA>}"
if ! [[ "$TARGET" =~ ^[0-9a-f]{40}$ ]]; then
  die "Expected 40-hex commit SHA; got: $TARGET"
fi

cd "$APP_DIR"

log "Rolling back to $TARGET (skipping database migrations)"
git fetch --prune origin
git reset --hard "$TARGET"

ACTUAL="$(git rev-parse HEAD)"
[ "$ACTUAL" = "$TARGET" ] || die "Expected HEAD=$TARGET but got $ACTUAL"

log "Python environment"
if [ ! -x .venv/bin/python ]; then
  python3.12 -m venv .venv
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -e .

# Restore previous frontend build if available
if sudo test -d "${WEB_ROOT}.prev"; then
  log "Restoring previous frontend build"
  sudo rsync -a --delete "${WEB_ROOT}.prev/" "$WEB_ROOT"/
else
  log "No previous frontend build found; rebuilding"
  (
    cd frontend
    npm ci --no-audit --no-fund
    npm run build
  )
  sudo rsync -a --delete frontend/dist/ "$WEB_ROOT"/
fi

log "Restarting services"
for svc in "${SERVICES[@]}"; do
  sudo systemctl restart "just4park-$svc"
done
sudo systemctl reload nginx

log "Health checks"
failed=0
for entry in "${HEALTH_ENDPOINTS[@]}"; do
  name="${entry%%:*}"
  port="${entry##*:}"
  ok=0
  for _ in $(seq 1 15); do
    if curl -fsS "http://127.0.0.1:$port/health" >/dev/null 2>&1; then
      ok=1; break
    fi
    sleep 2
  done
  if [ "$ok" -eq 1 ]; then
    log "$name (:$port) healthy"
  else
    log "$name (:$port) UNHEALTHY"
    failed=1
  fi
done

if [ "$failed" -ne 0 ]; then
  die "Rollback health checks failed"
fi

DEPLOY_RECORD="/var/lib/just4park/deploy-history"
sudo mkdir -p "$(dirname "$DEPLOY_RECORD")"
printf '%s %s ROLLBACK\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$ACTUAL" | sudo tee -a "$DEPLOY_RECORD" >/dev/null
log "Rollback complete ($ACTUAL)"
