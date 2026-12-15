#!/usr/bin/env bash
# Run Appeals backend tests against a disposable tmpfs PostgreSQL (never RDS/active DB).
# Usage: scripts/appeals-test.sh [pytest args...]   (default: tests/appeals_service -q)
set -euo pipefail
cd "$(dirname "$0")/.."
unset COMPOSE_FILE
PROJECT=appeals-sprint02-test
export APPEALS_SPRINT02_ADMIN_PASSWORD="admin_$(openssl rand -hex 12)"
RUNNER_PW="runner_$(openssl rand -hex 12)"
export APPEALS_SPRINT02_SOURCE_REVISION="$(.venv/bin/python -c 'from scripts.database_target_guard import expected_source_revision as e; print(e("."))')"
dc() { docker compose -p "$PROJECT" -f compose.appeals-test.yml "$@"; }
trap 'dc down -v >/dev/null 2>&1 || true' EXIT
dc up -d --wait postgres 2>/dev/null || { dc up -d postgres; sleep 6; }
for _ in $(seq 1 30); do dc exec -T postgres pg_isready -U appeals_sprint02_admin -d appeals_sprint02_test >/dev/null 2>&1 && break; sleep 1; done
dc exec -T postgres psql -v ON_ERROR_STOP=1 -U appeals_sprint02_admin -d appeals_sprint02_test >/dev/null <<SQL
CREATE ROLE appeals_sprint02_runner LOGIN NOSUPERUSER PASSWORD '${RUNNER_PW}';
ALTER DATABASE appeals_sprint02_test OWNER TO appeals_sprint02_runner;
ALTER SCHEMA public OWNER TO appeals_sprint02_runner;
CREATE EXTENSION IF NOT EXISTS vector;
SQL
export APPEALS_ISOLATED_TEST_DATABASE_URL="postgresql+asyncpg://appeals_sprint02_runner:${RUNNER_PW}@127.0.0.1:55463/appeals_sprint02_test"
if [ $# -eq 0 ]; then set -- tests/appeals_service -q; fi
.venv/bin/pytest "$@"
