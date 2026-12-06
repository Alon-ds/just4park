#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

FRONTEND_PORT="${FRONTEND_PORT:-5173}"
BACKEND_SERVICES=(
  "user-service:8001:services.user_service.main:app"
  "public-lots-service:8002:services.public_lots_service.main:app"
  "marketplace-service:8003:services.marketplace_service.main:app"
  "ai-service:8004:services.ai_service.main:app"
  "appeals-service:8005:services.appeals_service.main:app"
)

cleanup() {
  echo ""
  echo "Shutting down..."
  kill $(jobs -p) 2>/dev/null || true
  wait 2>/dev/null || true
  echo "All services stopped."
}
trap cleanup EXIT INT TERM

echo "=== just4park local startup ==="

# 1. Ensure Postgres is running
if ! docker compose ps postgres --status running --format '{{.Name}}' 2>/dev/null | grep -q postgres; then
  echo "[1/4] Starting Postgres..."
  docker compose up -d postgres
  echo "Waiting for Postgres health check..."
  until docker compose exec -T postgres pg_isready -U postgres -d just4park >/dev/null 2>&1; do
    sleep 1
  done
else
  echo "[1/4] Postgres already running."
fi

# 2. Ensure test database exists
docker compose exec -T postgres psql -U postgres -tc \
  "SELECT 1 FROM pg_database WHERE datname='just4park_test'" \
  | grep -q 1 || \
  docker compose exec -T postgres psql -U postgres -c "CREATE DATABASE just4park_test"

# 3. Run Alembic migrations
echo "[2/4] Running migrations..."
ENV=dev uv run alembic upgrade head 2>&1 | tail -1

# 4. Start backend services
echo "[3/4] Starting backend services..."
for svc in "${BACKEND_SERVICES[@]}"; do
  IFS=: read -r name port module <<< "$svc"
  ENV=dev uv run uvicorn "$module" --host 127.0.0.1 --port "$port" --reload &
  echo "  $name on :$port"
done

# 5. Start frontend
echo "[4/4] Starting frontend on :$FRONTEND_PORT..."
(cd frontend && npm run dev -- --port "$FRONTEND_PORT") &

echo ""
echo "Ready — open http://localhost:$FRONTEND_PORT"
echo "Press Ctrl-C to stop all services."
wait
