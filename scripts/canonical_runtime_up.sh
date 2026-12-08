#!/usr/bin/env bash
# Permanent local canonical runtime launcher for the V45 backend stack.
#
# Recreates the six canonical backend containers (user, public-lots,
# marketplace, ai, appeals, cv) that back the website at
# http://127.0.0.1:5199/, with the AWS routing configuration and read-only
# credential mount that `public-lots` needs for live Amazon Location routing.
#
# Design principles (do not weaken):
#   - Read-only toward git, Postgres volumes and AWS credentials.
#   - Never deletes databases, volumes or historical containers.
#   - Previous canonical containers are renamed as rollback records, never
#     removed. Rollback is `scripts/canonical_runtime_rollback.sh`.
#   - A paid AWS routing call is NEVER issued here; that is the job of the
#     preflight gate in `scripts/canonical_release_gate.sh`.
#   - Secrets are only passed in via a read-only bind mount; no secret is
#     ever written to env, logs, process args or committed files.
#
# Usage: scripts/canonical_runtime_up.sh [REVISION]
#   REVISION defaults to the current `git rev-parse --short HEAD` and must
#   match an existing `just4park-v45-api:<REV>` image already built with
#   scripts/build_local_images.sh.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

REVISION="${1:-$(git -C "${REPO_ROOT}" rev-parse --short=8 HEAD)}"
IMAGE="just4park-v45-api:${REVISION}"
NAME_PREFIX="j4p-canonical"
ROLLBACK_PREFIX="j4p-rollback"

# Port layout: canonical isolated services at 18101-18106 (offset 10100).
# These are the ONLY ports the canonical frontend proxy (port 5199) hits;
# see frontend/vite.config.ts and docs/runtime/RUNTIME-MANAGER.md.
declare -a SERVICES=(
  "user:8001:18101:services.user_service.main:app"
  "public-lots:8002:18102:services.public_lots_service.main:app"
  "marketplace:8003:18103:services.marketplace_service.main:app"
  "ai:8004:18104:services.ai_service.main:app"
  "appeals:8005:18105:services.appeals_service.main:app"
  "cv:8006:18106:services.cv_edge_service.main:app"
)

# Shared dev-DB coordinates. The historical database on 5433 is NEVER
# targeted. host.docker.internal resolves to the host loopback on macOS.
DB_HOST="${J4P_DB_HOST:-host.docker.internal}"
DB_PORT="${J4P_DB_PORT:-55439}"
DB_NAME="${J4P_DB_NAME:-just4park_cp003_auth}"
DATABASE_URL="postgresql+asyncpg://postgres:postgres@${DB_HOST}:${DB_PORT}/${DB_NAME}"

# Dev secrets used by the existing isolated stack. Production boot refuses
# these values; see services/shared/config.py. ENV=dev is pinned.
ENV_VALUE="dev"
JWT_SECRET="${J4P_JWT_SECRET:-local-candidate-auth-secret}"
INTERNAL_API_KEY="${J4P_INTERNAL_API_KEY:-local-candidate-internal-key}"

# AWS routing. The credential directory is bind-mounted read-only; the key
# itself is never read by this script, never logged, never put in env.
AWS_HOST_DIR="${J4P_AWS_HOST_DIR:-${HOME}/.aws/just4park-routing}"
AWS_CONTAINER_DIR="/run/aws"
AWS_KEY_FILE_HOST="${AWS_HOST_DIR}/location-api-key"
AWS_KEY_FILE_CONTAINER="${AWS_CONTAINER_DIR}/location-api-key"

log()  { printf '%s [canonical-up] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
err()  { printf '%s [canonical-up] ERROR: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }

preflight_aws_mount() {
  # The public-lots service is the ONLY service that needs the mount.
  # ai/appeals use separate Anthropic/Bedrock credentials; not provisioned
  # by this launcher. See docs/runtime/CANONICAL-AWS-ROUTING.md.
  if [ ! -r "${AWS_KEY_FILE_HOST}" ]; then
    err "AWS routing key not readable at ${AWS_KEY_FILE_HOST}"
    err "Create it per docs/runtime/CANONICAL-AWS-ROUTING.md before launching."
    return 1
  fi
  local key_bytes
  key_bytes="$(wc -c <"${AWS_KEY_FILE_HOST}" | tr -d ' ')"
  if [ "${key_bytes}" -lt 32 ]; then
    err "AWS routing key at ${AWS_KEY_FILE_HOST} looks empty or truncated (${key_bytes} bytes)"
    return 1
  fi
  log "AWS routing key present (${key_bytes} bytes); read-only mount prepared"
}

preflight_image() {
  if ! docker image inspect "${IMAGE}" >/dev/null 2>&1; then
    err "Image ${IMAGE} not found locally. Build it first: scripts/build_local_images.sh"
    return 1
  fi
  log "Image ${IMAGE} present"
}

rotate_rollback() {
  # Rename an existing canonical container to a rollback name, preserving
  # its state for recovery. Never removes containers; a human is the only
  # thing that may `docker rm` a rollback record.
  local name="$1" rollback="$2"
  if docker inspect "${name}" >/dev/null 2>&1; then
    # If a previous rollback with the same name exists, append a suffix.
    local final="${rollback}"
    local suffix=1
    while docker inspect "${final}" >/dev/null 2>&1; do
      final="${rollback}-${suffix}"
      suffix=$((suffix + 1))
    done
    docker stop "${name}" >/dev/null 2>&1 || true
    docker rename "${name}" "${final}"
    log "Preserved ${name} as rollback record ${final}"
  fi
}

start_service() {
  local service="$1" internal_port="$2" host_port="$3" module="$4"
  local name="${NAME_PREFIX}-${service}-${REVISION}-v45"
  local rollback="${ROLLBACK_PREFIX}-${service}-${REVISION}-v45-pre-aws"

  rotate_rollback "${name}" "${rollback}"

  local -a args=(
    run -d
    --name "${name}"
    --restart unless-stopped
    --network bridge
    -p "127.0.0.1:${host_port}:${internal_port}"
    -e "ENV=${ENV_VALUE}"
    -e "DATABASE_URL=${DATABASE_URL}"
    -e "JWT_SECRET=${JWT_SECRET}"
    -e "INTERNAL_API_KEY=${INTERNAL_API_KEY}"
    --label "org.opencontainers.image.revision=${REVISION}"
    --label "org.opencontainers.image.source=https://github.com/Alon-ds/just4park"
    --label "just4park.runtime=canonical-v45"
    --label "just4park.service=${service}"
  )

  # Only public-lots needs the AWS routing mount and env today. Keeping the
  # others free of the mount is a least-privilege choice and matches the
  # user's "do not assume all services need the same credentials" rule.
  if [ "${service}" = "public-lots" ]; then
    args+=(
      -v "${AWS_HOST_DIR}:${AWS_CONTAINER_DIR}:ro"
      -e "AWS_REGION=us-east-1"
      -e "AWS_LOCATION_API_KEY_FILE=${AWS_KEY_FILE_CONTAINER}"
      -e "SEARCH_V2_ROUTING_ENABLED=true"
      -e "SEARCH_V2_ROUTE_CALLS_PER_DAY=2000"
      --label "just4park.aws.routing=enabled"
    )
  fi

  args+=(
    "${IMAGE}"
    uvicorn "${module}" --host 0.0.0.0 --port "${internal_port}"
  )

  docker "${args[@]}" >/dev/null
  log "Started ${name} on 127.0.0.1:${host_port}"
}

wait_health() {
  local host_port="$1" name="$2"
  for _ in $(seq 1 30); do
    local code
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:${host_port}/health" || echo 000)"
    if [ "${code}" = "200" ]; then
      log "${name} /health OK on ${host_port}"
      return 0
    fi
    sleep 1
  done
  err "${name} did not become healthy on ${host_port} within 30s"
  return 1
}

main() {
  preflight_image
  preflight_aws_mount

  for row in "${SERVICES[@]}"; do
    IFS=: read -r service internal host module <<<"${row}"
    start_service "${service}" "${internal}" "${host}" "${module}"
  done

  for row in "${SERVICES[@]}"; do
    IFS=: read -r service internal host module <<<"${row}"
    wait_health "${host}" "${NAME_PREFIX}-${service}-${REVISION}-v45"
  done

  log "Canonical runtime up on 18101-18106 for revision ${REVISION}"
  log "Run scripts/canonical_release_gate.sh next to verify AWS routing."
}

main "$@"
