#!/usr/bin/env bash
set -euo pipefail

INTERNAL_API_KEY="${INTERNAL_API_KEY:-$(grep '^INTERNAL_API_KEY=' /Users/alon/Desktop/just4park-master/.env | cut -d= -f2)}"
INGEST_URL="${INGEST_URL:-http://127.0.0.1:8002/v1/lots/ingest}"
LOG_FILE="${HOME}/.just4park-backups/gis_poller.log"

timestamp() { date -u +"%Y-%m-%dT%H:%M:%SZ"; }

result=$(curl -s --max-time 30 -X POST "$INGEST_URL" \
  -H "X-Internal-Key: $INTERNAL_API_KEY" \
  -H "Content-Type: application/json" 2>&1) || true

echo "$(timestamp) $result" >> "$LOG_FILE"

if echo "$result" | grep -q '"lots_upserted"'; then
  echo "$result"
else
  echo "$(timestamp) ERROR: $result" >&2
  exit 1
fi
