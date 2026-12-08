#!/usr/bin/env bash
# Roll back the canonical runtime to the most recent preserved set.
#
# Rollback records are docker containers named
#   j4p-rollback-<service>-<rev>-v45-pre-aws[-N]
# written by scripts/canonical_runtime_up.sh. This script never removes a
# rollback record and never deletes a database, volume or credential.
#
# Usage: scripts/canonical_runtime_rollback.sh <REVISION>

set -euo pipefail

REVISION="${1:-}"
if [ -z "${REVISION}" ]; then
  echo "Usage: $0 <REVISION>" >&2
  exit 2
fi

declare -a SERVICES=(user public-lots marketplace ai appeals cv)

for service in "${SERVICES[@]}"; do
  current="j4p-canonical-${service}-${REVISION}-v45"
  rollback="j4p-rollback-${service}-${REVISION}-v45-pre-aws"
  if ! docker inspect "${rollback}" >/dev/null 2>&1; then
    echo "WARN: no rollback record ${rollback}; skipping ${service}" >&2
    continue
  fi
  if docker inspect "${current}" >/dev/null 2>&1; then
    stash="j4p-rollback-superseded-${current}-$(date -u +%Y%m%dT%H%M%SZ)"
    docker stop "${current}" >/dev/null 2>&1 || true
    docker rename "${current}" "${stash}"
    echo "Stashed current ${current} as ${stash}"
  fi
  docker rename "${rollback}" "${current}"
  docker start "${current}" >/dev/null
  echo "Rolled back ${service}: ${rollback} -> ${current} (started)"
done
