#!/bin/bash
# Refresh routing credentials and recreate only public-lots-service.
# Usage: bash scripts/aws_routing_up.sh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROUTING_DIR="${HOME}/.aws/just4park-routing"
SECRETS_DIR="${HOME}/.just4park-secrets"

for required in \
  "${ROUTING_DIR}/compose.routing.yaml" \
  "${ROUTING_DIR}/routing-config" \
  "${SECRETS_DIR}/compose.location-key.yaml" \
  "${SECRETS_DIR}/location-api-key"; do
  if [[ ! -f "${required}" ]]; then
    echo "Required local routing configuration is missing: ${required}" >&2
    exit 1
  fi
done

PG_CONTAINER="just4park-postgres-1"
PG_IDENTITY="$(docker inspect --format '{{.State.Running}}|{{index .Config.Labels "com.docker.compose.project"}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}|{{index .Config.Labels "com.docker.compose.service"}}' "${PG_CONTAINER}")"
if [[ "${PG_IDENTITY}" != "true|just4park|${ROOT_DIR}|postgres" ]]; then
  echo "Refusing service recreation: active PostgreSQL Compose identity does not match this checkout." >&2
  exit 1
fi

SCHEMA_READY="$(docker exec "${PG_CONTAINER}" psql -U postgres -d just4park -Atqc \
  "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='occupancy_snapshots' AND column_name='collection_cycle_id')")"
if [[ "${SCHEMA_READY}" != "t" ]]; then
  echo "Refusing service recreation: occupancy_snapshots.collection_cycle_id is absent. The required database migration needs its own approved plan; this script will not run it." >&2
  exit 1
fi

python3 "${ROOT_DIR}/scripts/refresh_aws_routing_credentials.py" \
  --directory "${ROUTING_DIR}" --profile default

SOURCE_REVISION="$(git -C "${ROOT_DIR}" rev-parse --short HEAD)"
cd "${ROOT_DIR}"
git -C "${ROOT_DIR}" archive --format=tar HEAD | docker build \
  --build-arg "SOURCE_REVISION=${SOURCE_REVISION}" \
  -t just4park-public-lots-service -
docker compose -p just4park \
  -f docker-compose.yml \
  -f docker-compose.override.yml \
  -f "${ROUTING_DIR}/compose.routing.yaml" \
  -f "${SECRETS_DIR}/compose.location-key.yaml" \
  up -d --no-build --no-deps public-lots-service
