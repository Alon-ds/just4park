#!/usr/bin/env bash
# Stop the managed Just4Park frontend.
#
# Stops ONLY the supervisor we started (proven by the pid file + command
# line) and lets it stop its own child. It never kills a process just
# because it holds the port. --takeover additionally reclaims a frontend
# that is clearly a stale MANAGED process (started from our worktree) but
# whose pid file we lost; it still refuses to touch anything else.
#
# shellcheck shell=bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

TAKEOVER=0
[ "${1:-}" = "--takeover" ] && TAKEOVER=1

acquire_lock "stop.sh" || exit 1
trap release_lock EXIT

# If launchd owns it, stop via launchd so it does not immediately respawn.
if command -v launchctl >/dev/null 2>&1 && \
   launchctl list 2>/dev/null | grep -q "${J4P_RT_LAUNCHD_LABEL}"; then
  log "stopping via launchd (disabling KeepAlive respawn)"
  launchctl bootout "gui/$(id -u)/${J4P_RT_LAUNCHD_LABEL}" 2>/dev/null \
    || launchctl stop "${J4P_RT_LAUNCHD_LABEL}" 2>/dev/null || true
fi

pid="$(read_pid)"
if is_managed_supervisor "${pid}"; then
  log "stopping managed supervisor pid ${pid}"
  kill -TERM "${pid}" 2>/dev/null || true
  for _ in $(seq 1 20); do pid_alive "${pid}" || break; sleep 0.5; done
  if pid_alive "${pid}"; then
    warn "supervisor ${pid} did not exit on TERM; sending KILL"
    kill -KILL "${pid}" 2>/dev/null || true
  fi
  rm -f "${PID_FILE}" "${META_FILE}"
  log "stopped"
  exit 0
fi

# No live managed supervisor by pid file.
holder="$(pid_on_port "${J4P_RT_FRONTEND_PORT}")"
if [ -z "${holder}" ]; then
  log "nothing to stop; port ${J4P_RT_FRONTEND_PORT} is free"
  rm -f "${PID_FILE}" "${META_FILE}"
  exit 0
fi

if port_is_ours "${J4P_RT_FRONTEND_PORT}"; then
  if [ "${TAKEOVER}" -eq 1 ]; then
    warn "--takeover: reclaiming stale MANAGED frontend pid ${holder} (cwd=$(proc_cwd "${holder}"))"
    kill -TERM "${holder}" 2>/dev/null || true
    sleep 2
    pid_alive "${holder}" && kill -KILL "${holder}" 2>/dev/null || true
    rm -f "${PID_FILE}" "${META_FILE}"
    exit 0
  fi
  err "port ${J4P_RT_FRONTEND_PORT} is held by a frontend from our worktree (pid ${holder}) but not tracked by this manager."
  err "Re-run with --takeover to reclaim it, after confirming no other agent owns it."
  exit 1
fi

err "port ${J4P_RT_FRONTEND_PORT} is held by a process we do not manage (pid ${holder}, cwd=$(proc_cwd "${holder}")); NOT terminating it."
exit 1
