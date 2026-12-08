#!/usr/bin/env bash
# Long-running supervisor for the canonical Just4Park frontend.
#
# This is the single managed unit. It is launched by start.sh (via nohup) or
# by launchd (install-launchagent.sh). It:
#   - verifies the worktree is on the expected branch (refuses otherwise),
#   - launches Vite as a child on the canonical port with the pinned backend
#     port offset,
#   - restarts the child if it crashes, with a restart-loop guard,
#   - periodically probes the live site and restarts a hung child,
#   - on SIGTERM/SIGINT, stops ONLY its own child and exits cleanly.
#
# It never pulls/merges/resets git, never touches Postgres, Docker volumes or
# AWS credentials, and never kills a process it did not start.
#
# shellcheck shell=bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

CHILD_PID=""

cleanup() {
  log "supervisor received stop signal; stopping managed frontend child ${CHILD_PID:-none}"
  if [ -n "${CHILD_PID}" ] && pid_alive "${CHILD_PID}"; then
    kill -TERM "${CHILD_PID}" 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do pid_alive "${CHILD_PID}" || break; sleep 0.5; done
    pid_alive "${CHILD_PID}" && kill -KILL "${CHILD_PID}" 2>/dev/null || true
  fi
  rm -f "${PID_FILE}"
  release_lock
  exit 0
}
trap cleanup TERM INT

# --- Restart-loop guard ---------------------------------------------------
# Append the current epoch and count how many launches happened in the
# window. Over the limit -> cool down instead of thrashing.
restart_loop_tripped() {
  local now window max count cutoff
  now="$(date +%s)"
  window="${J4P_RT_RESTART_WINDOW_SECONDS}"
  max="${J4P_RT_RESTART_MAX}"
  cutoff=$((now - window))
  printf '%s\n' "${now}" >>"${RESTART_LOG}"
  # Keep only recent entries.
  if [ -f "${RESTART_LOG}" ]; then
    awk -v c="${cutoff}" '$1 >= c' "${RESTART_LOG}" >"${RESTART_LOG}.tmp" 2>/dev/null || true
    mv "${RESTART_LOG}.tmp" "${RESTART_LOG}" 2>/dev/null || true
  fi
  count="$(wc -l <"${RESTART_LOG}" | tr -d ' ')"
  [ "${count}" -gt "${max}" ]
}

launch_child() {
  local offset="${J4P_RT_BACKEND_PORT_OFFSET}"
  log "launching frontend: cwd=$(FRONTEND_DIR) port=${J4P_RT_FRONTEND_PORT} offset=${offset} branch=$(worktree_branch) sha=$(worktree_sha)"
  worktree_sha >"${STARTED_SHA_FILE}" 2>/dev/null || true
  (
    cd "$(FRONTEND_DIR)"
    exec env J4P_BACKEND_PORT_OFFSET="${offset}" \
      npm run dev -- \
      --host "${J4P_RT_FRONTEND_HOST}" \
      --port "${J4P_RT_FRONTEND_PORT}" \
      --strictPort
  ) >>"${FRONTEND_LOG}" 2>&1 &
  CHILD_PID="$!"
  log "frontend child pid ${CHILD_PID}"
}

# --- Startup guards -------------------------------------------------------

if ! verify_branch; then
  err "refusing to start; cooling down ${J4P_RT_RESTART_COOLDOWN_SECONDS}s to avoid a boot loop"
  sleep "${J4P_RT_RESTART_COOLDOWN_SECONDS}"
  exit 1
fi

# If the port is held by something that is NOT ours, do not fight it.
holder="$(pid_on_port "${J4P_RT_FRONTEND_PORT}")"
if [ -n "${holder}" ] && ! port_is_ours "${J4P_RT_FRONTEND_PORT}"; then
  err "port ${J4P_RT_FRONTEND_PORT} is held by foreign pid ${holder} (cwd=$(proc_cwd "${holder}")); refusing to start to avoid terminating unrelated work. Resolve manually."
  sleep "${J4P_RT_RESTART_COOLDOWN_SECONDS}"
  exit 1
fi

# Record ourselves as the managed supervisor.
printf '%s' "$$" >"${PID_FILE}"
{
  printf 'supervisor_pid=%s\n' "$$"
  printf 'worktree=%s\n' "${J4P_RT_WORKTREE}"
  printf 'branch=%s\n' "$(worktree_branch)"
  printf 'sha=%s\n' "$(worktree_sha)"
  printf 'port=%s\n' "${J4P_RT_FRONTEND_PORT}"
  printf 'offset=%s\n' "${J4P_RT_BACKEND_PORT_OFFSET}"
  printf 'started_at=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} >"${META_FILE}"

log "supervisor $$ online for ${J4P_RT_WORKTREE} (${J4P_RT_EXPECTED_BRANCH})"

# --- Supervise loop -------------------------------------------------------
fail_count=0
launch_child

while true; do
  if ! pid_alive "${CHILD_PID}"; then
    warn "frontend child ${CHILD_PID} exited"
    if restart_loop_tripped; then
      err "restart loop detected (> ${J4P_RT_RESTART_MAX} in ${J4P_RT_RESTART_WINDOW_SECONDS}s); cooling down ${J4P_RT_RESTART_COOLDOWN_SECONDS}s"
      sleep "${J4P_RT_RESTART_COOLDOWN_SECONDS}"
    fi
    fail_count=0
    launch_child
  fi

  # Health probe: process may be alive but not serving (e.g. wrong offset,
  # stuck HMR). Restart after a threshold of consecutive failures.
  sleep "${J4P_RT_HEALTH_INTERVAL_SECONDS}"
  if pid_alive "${CHILD_PID}"; then
    if frontend_up; then
      fail_count=0
    else
      fail_count=$((fail_count + 1))
      warn "frontend not serving 200 (${fail_count}/${J4P_RT_HEALTH_FAIL_THRESHOLD})"
      if [ "${fail_count}" -ge "${J4P_RT_HEALTH_FAIL_THRESHOLD}" ]; then
        err "frontend hung; restarting managed child ${CHILD_PID}"
        kill -TERM "${CHILD_PID}" 2>/dev/null || true
        sleep 2
        pid_alive "${CHILD_PID}" && kill -KILL "${CHILD_PID}" 2>/dev/null || true
        fail_count=0
      fi
    fi
  fi
done
