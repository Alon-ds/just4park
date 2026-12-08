#!/usr/bin/env bash
# Canonical runtime release gate.
#
# Verifies the running V45 canonical backend stack is actually fit to serve
# the website at http://127.0.0.1:5199/ -- NOT just that /health returns 200.
# A passing /health alone is explicitly insufficient for release acceptance.
#
# Gate checks (all must pass):
#   1. public-lots container has SEARCH_V2_ROUTING_ENABLED=true and a
#      non-empty AWS_LOCATION_API_KEY_FILE pointing at a readable file
#      inside the container.
#   2. The frontend proxy on 127.0.0.1:5199 answers /api/lots/health 200.
#   3. A real Amazon Location driving-eta call via the frontend proxy
#      returns `source: amazon_location_routes` and a positive integer
#      duration_seconds -- the one true end-to-end test.
#   4. A `POST /v1/lots/search/v2` call that includes an `origin` returns
#      `routing_active: true` and at least one recommendation whose
#      `walking.duration_seconds` is a positive integer. This is the
#      pedestrian-routing verification: Search V2 is the only live path
#      that exercises `routing_policy.walk()`.
#
# The gate prints a single machine-readable PASS/FAIL summary at the end
# and exits non-zero if any check failed. It never prints secrets.
#
# Usage: scripts/canonical_release_gate.sh
# Env:   J4P_RELEASE_GATE_USER_ID (UUID of a seeded driver), required.
#        J4P_JWT_SECRET defaults to the canonical dev secret.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

FRONTEND="${J4P_FRONTEND_URL:-http://127.0.0.1:5199}"
DIRECT="${J4P_PUBLIC_LOTS_URL:-http://127.0.0.1:18102}"
JWT_SECRET="${J4P_JWT_SECRET:-local-candidate-auth-secret}"
USER_ID="${J4P_RELEASE_GATE_USER_ID:-}"

fail_count=0
pass_count=0
declare -a results

record() {
  local kind="$1" message="$2"
  results+=("${kind} ${message}")
  if [ "${kind}" = "PASS" ]; then
    pass_count=$((pass_count + 1))
  else
    fail_count=$((fail_count + 1))
  fi
}

require_user_id() {
  if [ -z "${USER_ID}" ]; then
    echo "J4P_RELEASE_GATE_USER_ID must be set to a seeded driver UUID." >&2
    exit 2
  fi
}

mint_jwt() {
  # Mint the JWT inside the public-lots container so we reuse its
  # python-jose install and never require extra host deps. The secret
  # is passed on stdin so it never appears in the command line.
  local rev name
  rev="$(container_revision)"
  name="j4p-canonical-public-lots-${rev}-v45"
  printf '%s\n%s\n' "${JWT_SECRET}" "${USER_ID}" \
    | docker exec -i "${name}" python3 -c '
import sys, datetime
from jose import jwt
secret = sys.stdin.readline().strip()
user_id = sys.stdin.readline().strip()
now = int(datetime.datetime.now(datetime.UTC).timestamp())
print(jwt.encode(
    {"sub": user_id, "roles": ["driver"], "iat": now, "exp": now + 300},
    secret,
    algorithm="HS256",
))
'
}

container_revision() {
  local name
  name="$(docker ps --filter "label=just4park.runtime=canonical-v45" \
                    --filter "label=just4park.service=public-lots" \
                    --format '{{.Names}}' | head -n1)"
  # Fallback: match the canonical naming pattern directly for containers
  # launched before the labels were added.
  if [ -z "${name}" ]; then
    name="$(docker ps --format '{{.Names}}' \
      | grep -E '^j4p-canonical-public-lots-[0-9a-f]+-v45$' \
      | head -n1)"
  fi
  printf '%s' "${name}" | sed -E 's/^j4p-canonical-public-lots-([0-9a-f]+)-v45$/\1/'
}

check_container_config() {
  local rev
  rev="$(container_revision)"
  if [ -z "${rev}" ]; then
    record FAIL "canonical public-lots container not running"
    return
  fi
  local name="j4p-canonical-public-lots-${rev}-v45"
  local routing_enabled key_path
  routing_enabled="$(docker exec "${name}" sh -c 'printf %s "${SEARCH_V2_ROUTING_ENABLED:-}"')"
  key_path="$(docker exec "${name}" sh -c 'printf %s "${AWS_LOCATION_API_KEY_FILE:-}"')"
  if [ "${routing_enabled}" != "true" ]; then
    record FAIL "SEARCH_V2_ROUTING_ENABLED=${routing_enabled:-<empty>} (expected true)"
    return
  fi
  if [ -z "${key_path}" ]; then
    record FAIL "AWS_LOCATION_API_KEY_FILE unset in ${name}"
    return
  fi
  if ! docker exec "${name}" test -r "${key_path}"; then
    record FAIL "AWS key not readable at ${key_path} inside ${name}"
    return
  fi
  record PASS "routing enabled and key readable in ${name}"
}

check_frontend_health() {
  local code
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 "${FRONTEND}/api/lots/health" || echo 000)"
  if [ "${code}" = "200" ]; then
    record PASS "frontend proxy /api/lots/health 200"
  else
    record FAIL "frontend proxy /api/lots/health returned ${code}"
  fi
}

check_eta() {
  local label="$1" path="$2" body="$3" tok="$4"
  local response seconds source
  response="$(curl -s --max-time 8 -X POST "${FRONTEND}${path}" \
    -H "Authorization: Bearer ${tok}" -H "Content-Type: application/json" \
    -d "${body}" || echo '{}')"
  seconds="$(printf '%s' "${response}" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
    v = d.get("duration_seconds")
    print(v if isinstance(v, int) and v > 0 else "")
except Exception:
    print("")
')"
  source="$(printf '%s' "${response}" | python3 -c '
import json, sys
try:
    print(json.load(sys.stdin).get("source", ""))
except Exception:
    print("")
')"
  if [ -n "${seconds}" ] && [ "${source}" = "amazon_location_routes" ]; then
    record PASS "${label} eta ${seconds}s via amazon_location_routes"
  else
    record FAIL "${label} eta failed (source=${source:-?})"
  fi
}

check_search_v2_walking() {
  # Search V2 is the only live path that exercises routing_policy.walk().
  # We send a Tel Aviv destination with a nearby origin and check that the
  # response reports routing_active=true and at least one walking duration.
  local tok="$1"
  local body='{
    "origin":{"lat":32.0853,"lon":34.7818},
    "destination":{"lat":32.0820,"lon":34.7810},
    "radius_m":1500,
    "parking_kind":"public",
    "routing_enabled":true
  }'
  local response
  response="$(curl -s --max-time 15 -X POST \
    "${FRONTEND}/api/lots/v1/lots/search/v2" \
    -H "Authorization: Bearer ${tok}" -H "Content-Type: application/json" \
    -d "${body}" || echo '{}')"
  local summary
  summary="$(printf '%s' "${response}" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    print("parse-error")
    sys.exit()
if not d.get("routing_active"):
    print("routing_inactive")
    sys.exit()
walking = [
    r.get("walking", {}).get("duration_seconds")
    for r in d.get("recommendations", [])
]
walking = [w for w in walking if isinstance(w, int) and w > 0]
if walking:
    print(f"ok {min(walking)}")
else:
    print("no_walking_duration")
')"
  case "${summary}" in
    ok\ *) record PASS "search/v2 walking leg ${summary#ok }s via live routing" ;;
    routing_inactive) record FAIL "search/v2 returned routing_active=false" ;;
    no_walking_duration) record FAIL "search/v2 had no positive walking duration" ;;
    *) record FAIL "search/v2 response parse error" ;;
  esac
}

main() {
  require_user_id
  check_container_config
  check_frontend_health
  local tok
  tok="$(mint_jwt)"
  if [ -z "${tok}" ]; then
    record FAIL "could not mint test JWT"
  else
    check_eta "driving" "/api/lots/v1/navigation/driving-eta" \
      '{"origin":{"lat":32.0853,"lon":34.7818},"destination":{"lat":32.0639,"lon":34.7636}}' \
      "${tok}"
    check_search_v2_walking "${tok}"
  fi

  printf '\n=== canonical release gate ===\n'
  for line in "${results[@]}"; do
    printf '  %s\n' "${line}"
  done
  printf '\nPASS=%d FAIL=%d\n' "${pass_count}" "${fail_count}"
  [ "${fail_count}" -eq 0 ]
}

main "$@"
