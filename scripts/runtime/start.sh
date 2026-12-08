#!/usr/bin/env bash
# Start the canonical Just4Park frontend under supervision.
#
# Idempotent: if our managed supervisor is already running, this is a no-op.
# If a launchd agent is installed and loaded, it delegates to launchd so
# there is exactly one owner. Otherwise it starts the supervisor with nohup
# so it survives terminal closure.
#
# shellcheck shell=bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

acquire_lock "start.sh" || exit 1
trap release_lock EXIT

# Already running and healthy?
existing="$(read_pid)"
if is_managed_supervisor "${existing}"; then
  log "managed supervisor already running (pid ${existing}); nothing to do"
  frontend_up && log "frontend is serving at $(frontend_url)/" || warn "supervisor up but frontend not yet serving"
  exit 0
fi

# Refuse to fight a foreign holder of the port.
holder="$(pid_on_port "${J4P_RT_FRONTEND_PORT}")"
if [ -n "${holder}" ] && ! port_is_ours "${J4P_RT_FRONTEND_PORT}"; then
  err "port ${J4P_RT_FRONTEND_PORT} is held by a process we do not manage (pid ${holder}, cwd=$(proc_cwd "${holder}"))."
  err "Not terminating unrelated work. Stop it yourself or run: scripts/runtime/stop.sh --takeover (only if you are sure it is a stale managed process)."
  exit 1
fi

verify_branch || { err "fix the worktree branch before starting; the manager never checks out for you"; exit 1; }

# Prefer launchd if the agent is installed and loaded.
if command -v launchctl >/dev/null 2>&1 && \
   launchctl list 2>/dev/null | grep -q "${J4P_RT_LAUNCHD_LABEL}"; then
  log "delegating start to launchd (${J4P_RT_LAUNCHD_LABEL})"
  launchctl kickstart -k "gui/$(id -u)/${J4P_RT_LAUNCHD_LABEL}" 2>/dev/null \
    || launchctl start "${J4P_RT_LAUNCHD_LABEL}"
else
  log "starting supervisor with nohup (no launchd agent loaded)"
  nohup bash "${RUNTIME_DIR}/supervise.sh" >>"${SUPERVISOR_LOG}" 2>&1 &
  disown || true
fi

# Wait for the site to come up.
for i in $(seq 1 30); do
  sleep 1
  if frontend_up; then
    log "frontend is serving at $(frontend_url)/ (after ${i}s)"
    exit 0
  fi
done
warn "frontend did not report healthy within 30s; check: scripts/runtime/status.sh and ${FRONTEND_LOG}"
exit 0
