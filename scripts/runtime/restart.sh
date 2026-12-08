#!/usr/bin/env bash
# Restart the managed Just4Park frontend: stop (ownership-aware) then start.
# shellcheck shell=bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "${HERE}/lib.sh"

log "restart requested"
bash "${HERE}/stop.sh" "${@}" || true
sleep 1
exec bash "${HERE}/start.sh"
