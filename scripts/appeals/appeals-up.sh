#!/usr/bin/env bash
# Start/restart Appeals with the full COMPOSE_FILE chain from .env and verify
# the effective runtime config is the approved Bedrock config (not Safe Mode).
set -euo pipefail
cd "$(dirname "$0")/../.."
unset JUST4PARK_ENV_FILE
CF="$(grep -E '^COMPOSE_FILE=' .env | cut -d= -f2-)"
[ -n "$CF" ] || { echo "COMPOSE_FILE missing in .env" >&2; exit 1; }
case "$CF" in *compose.appeals-v9-safe.yml*) echo "Safe Mode file is in COMPOSE_FILE; refusing" >&2; exit 1;; esac
export COMPOSE_FILE="$CF"
docker compose up -d --force-recreate appeals-service
sleep 5
ENVOUT="$(docker compose exec -T appeals-service env)"
fail=0
check() { v="$(printf '%s\n' "$ENVOUT" | grep -E "^$1=" | cut -d= -f2-)"; printf '%-40s %s\n' "$1" "${v:-<unset>}"; [ "$v" = "$2" ] || fail=1; }
check APPEALS_EXTRACTION_PROVIDER bedrock
check APPEALS_DRAFTING_PROVIDER bedrock
check APPEALS_BEDROCK_DRAFTING_ENABLED true
check APPEALS_BEDROCK_MAX_REQUESTS 100
check APPEALS_BEDROCK_MAX_ESTIMATED_COST_USD 10.0
check APPEALS_BEDROCK_BUDGET_LEDGER_PATH /var/lib/just4park/appeals-budget/ledger.sqlite
docker compose exec -T appeals-service python -c "
import sqlite3;c=sqlite3.connect('/var/lib/just4park/appeals-budget/ledger.sqlite')
for (t,) in c.execute(\"select name from sqlite_master where type='table'\"): print('ledger table',t,c.execute(f'select count(*) from {t}').fetchone()[0])"
curl -fsS http://127.0.0.1:8005/health >/dev/null && echo "health: ok" || { echo "health: FAIL"; fail=1; }
[ $fail -eq 0 ] && echo "APPEALS RUNTIME OK" || { echo "APPEALS RUNTIME MISMATCH" >&2; exit 2; }
