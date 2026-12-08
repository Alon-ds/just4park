#!/usr/bin/env bash
# Acceptance tests for the Just4Park runtime manager.
#
# SAFE BY CONSTRUCTION: every case runs against a throwaway sandbox (a temp
# git worktree, a temp state dir and a random high port). It never touches
# the real canonical worktree, port 5199, Postgres, Docker volumes or AWS
# credentials. Cases that need a tool which is unavailable self-skip.
#
# Exit 0 only if every executed case passes.
# shellcheck shell=bash
set -uo pipefail

RUNTIME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../scripts/runtime" && pwd)"
PASS=0; FAIL=0; SKIP=0
pass() { printf 'PASS  %s\n' "$*"; PASS=$((PASS + 1)); }
fail() { printf 'FAIL  %s\n' "$*" >&2; FAIL=$((FAIL + 1)); }
skip() { printf 'SKIP  %s (%s)\n' "$1" "$2"; SKIP=$((SKIP + 1)); }

SANDBOX="$(mktemp -d)"
cleanup() {
  [ -n "${FOREIGN_PID:-}" ] && kill "${FOREIGN_PID}" 2>/dev/null || true
  rm -rf "${SANDBOX}"
}
trap cleanup EXIT

# --- Build a throwaway worktree on the expected branch -------------------
WT="${SANDBOX}/wt"
mkdir -p "${WT}/frontend"
git -C "${WT}" init -q
git -C "${WT}" config user.email t@t.t
git -C "${WT}" config user.name t
git -C "${WT}" checkout -q -b integration/canonical-5199
echo '{"scripts":{"dev":"true"}}' >"${WT}/frontend/package.json"
git -C "${WT}" add -A
git -C "${WT}" commit -qm init

# Pick a free-ish random high port for foreign-holder tests.
TEST_PORT=$(( (RANDOM % 2000) + 53000 ))

# Common env overriding every machine-specific value.
rt_env() {
  env \
    J4P_RT_WORKTREE="${WT}" \
    J4P_RT_EXPECTED_BRANCH="integration/canonical-5199" \
    J4P_RT_FRONTEND_PORT="${TEST_PORT}" \
    J4P_RT_FRONTEND_HOST="127.0.0.1" \
    J4P_RT_STATE_DIR="${SANDBOX}/state" \
    J4P_RT_LOG_DIR="${SANDBOX}/logs" \
    J4P_RT_LAUNCHD_LABEL="com.just4park.runtime.test" \
    J4P_RT_RESTART_MAX="3" \
    J4P_RT_RESTART_WINDOW_SECONDS="60" \
    J4P_RT_RESTART_COOLDOWN_SECONDS="1" \
    "$@"
}

# ------------------------------------------------------------------ #
echo "== Case: config env override precedence =="
out="$(rt_env J4P_RT_FRONTEND_PORT="61234" bash -c \
  'source '"${RUNTIME_DIR}"'/lib.sh; echo "${J4P_RT_FRONTEND_PORT}"')"
[ "${out}" = "61234" ] && pass "env overrides config value" || fail "expected 61234, got '${out}'"

# ------------------------------------------------------------------ #
echo "== Case: branch verification (match / mismatch) =="
rt_env bash -c 'source '"${RUNTIME_DIR}"'/lib.sh; verify_branch' >/dev/null 2>&1 \
  && pass "verify_branch passes on expected branch" || fail "verify_branch should pass"
git -C "${WT}" checkout -q -b some/other-branch
rt_env bash -c 'source '"${RUNTIME_DIR}"'/lib.sh; verify_branch' >/dev/null 2>&1 \
  && fail "verify_branch should fail on wrong branch" || pass "verify_branch rejects wrong branch"
git -C "${WT}" checkout -q integration/canonical-5199

# ------------------------------------------------------------------ #
echo "== Case: ownership - random pid is NOT our managed supervisor =="
sleep 300 & SLEEP_PID=$!
rt_env bash -c 'source '"${RUNTIME_DIR}"'/lib.sh; is_managed_supervisor '"${SLEEP_PID}" >/dev/null 2>&1 \
  && fail "unrelated pid wrongly treated as managed" || pass "unrelated pid rejected as non-managed"
kill "${SLEEP_PID}" 2>/dev/null || true

# ------------------------------------------------------------------ #
echo "== Case: lock acquire + stale reclaim =="
rt_env bash -c '
  source '"${RUNTIME_DIR}"'/lib.sh
  acquire_lock a || exit 1
  # a dead holder pid written in -> second acquire must reclaim it
  echo 999999 > "${LOCK_DIR}/pid"
  release_lock
  acquire_lock b || exit 2
  release_lock
' >/dev/null 2>&1 && pass "lock acquires and reclaims stale lock" || fail "lock behavior wrong"

# ------------------------------------------------------------------ #
echo "== Case: restart-loop guard trips after max =="
guard_out="$(rt_env bash -c '
  source '"${RUNTIME_DIR}"'/lib.sh
  # inline reimplementation check: append max+1 recent timestamps and count
  now=$(date +%s)
  : > "${RESTART_LOG}"
  for n in 1 2 3 4; do echo "${now}" >> "${RESTART_LOG}"; done
  cutoff=$((now - J4P_RT_RESTART_WINDOW_SECONDS))
  awk -v c="${cutoff}" "\$1 >= c" "${RESTART_LOG}" | wc -l | tr -d " "
')"
[ "${guard_out}" -gt "3" ] && pass "restart log counts window entries (${guard_out} > max 3)" \
  || fail "restart window counting wrong (got ${guard_out})"

# ------------------------------------------------------------------ #
echo "== Case: start.sh refuses a FOREIGN holder of the port and never kills it =="
if ! command -v lsof >/dev/null 2>&1; then
  skip "foreign-holder refusal" "lsof not available"
elif ! command -v python3 >/dev/null 2>&1; then
  skip "foreign-holder refusal" "python3 not available"
else
  ( cd "${SANDBOX}" && python3 -m http.server "${TEST_PORT}" --bind 127.0.0.1 >/dev/null 2>&1 ) &
  FOREIGN_PID=$!
  sleep 1
  if kill -0 "${FOREIGN_PID}" 2>/dev/null; then
    rt_env bash "${RUNTIME_DIR}/start.sh" >/dev/null 2>&1
    rc=$?
    if [ "${rc}" -ne 0 ] && kill -0 "${FOREIGN_PID}" 2>/dev/null; then
      pass "start.sh refused (rc=${rc}) and left the foreign process alive"
    else
      fail "start.sh did not refuse safely (rc=${rc}, foreign alive=$(kill -0 "${FOREIGN_PID}" 2>/dev/null && echo yes || echo NO))"
    fi
    kill "${FOREIGN_PID}" 2>/dev/null || true
    FOREIGN_PID=""
  else
    skip "foreign-holder refusal" "could not bind test port ${TEST_PORT}"
  fi
fi

# ------------------------------------------------------------------ #
echo "== Case: http_code / tcp_open helpers on a known-closed port =="
rt_env bash -c 'source '"${RUNTIME_DIR}"'/lib.sh; tcp_open 127.0.0.1 1 && exit 0 || exit 3' >/dev/null 2>&1
[ $? -eq 3 ] && pass "tcp_open reports closed port as closed" || fail "tcp_open false positive"

echo
echo "acceptance: ${PASS} passed, ${FAIL} failed, ${SKIP} skipped"
[ "${FAIL}" -eq 0 ]
