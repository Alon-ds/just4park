#!/usr/bin/env bash
# Shared library for the Just4Park permanent local runtime manager.
#
# Design principles (do not weaken):
#   - Single canonical frontend on the configured port.
#   - Ownership-aware: the manager only ever stops or restarts a process it
#     started and can prove is its own. It NEVER kills a process purely
#     because it holds the port.
#   - Read-only toward git, Docker, Postgres, volumes and AWS credentials.
#     It never pulls, merges, resets, deletes volumes or regenerates keys.
#   - Cheap local health checks only; it never issues paid AWS routing calls.
#
# shellcheck shell=bash

set -euo pipefail

# --- Locate the runtime tree and load configuration ----------------------

RUNTIME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${RUNTIME_DIR}/../.." && pwd)"

_load_config() {
  # Defaults from the committed example, then machine-local overrides, then
  # any J4P_RT_* already present in the environment (highest precedence).
  local example="${RUNTIME_DIR}/runtime.conf.example"
  local local_conf="${RUNTIME_DIR}/runtime.conf"
  local -a preserved=()
  local v
  for v in $(compgen -v J4P_RT_ || true); do
    preserved+=("${v}=${!v}")
  done
  # shellcheck disable=SC1090
  [ -f "${example}" ] && source "${example}"
  # shellcheck disable=SC1090
  [ -f "${local_conf}" ] && source "${local_conf}"
  local kv
  for kv in ${preserved[@]+"${preserved[@]}"}; do
    export "${kv?}"
  done
}
_load_config

mkdir -p "${J4P_RT_STATE_DIR}" "${J4P_RT_LOG_DIR}"

PID_FILE="${J4P_RT_STATE_DIR}/frontend.pid"
META_FILE="${J4P_RT_STATE_DIR}/frontend.meta"
LOCK_DIR="${J4P_RT_STATE_DIR}/frontend.lock"
RESTART_LOG="${J4P_RT_STATE_DIR}/restart.log"
SUPERVISOR_LOG="${J4P_RT_LOG_DIR}/supervisor.log"
FRONTEND_LOG="${J4P_RT_LOG_DIR}/frontend.log"
STARTED_SHA_FILE="${J4P_RT_STATE_DIR}/started.sha"

# --- Logging --------------------------------------------------------------

log()  { printf '%s [runtime] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
warn() { printf '%s [runtime] WARN: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }
err()  { printf '%s [runtime] ERROR: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }

FRONTEND_DIR() { printf '%s/frontend' "${J4P_RT_WORKTREE}"; }

# --- Ownership-aware locking ---------------------------------------------
# An atomic mkdir lock whose holder PID is recorded inside. A lock whose
# holder is dead is considered stale and reclaimed.

acquire_lock() {
  local who="$1"
  if mkdir "${LOCK_DIR}" 2>/dev/null; then
    printf '%s' "$$" >"${LOCK_DIR}/pid"
    printf '%s' "${who}" >"${LOCK_DIR}/owner"
    return 0
  fi
  local holder
  holder="$(cat "${LOCK_DIR}/pid" 2>/dev/null || echo "")"
  if [ -n "${holder}" ] && kill -0 "${holder}" 2>/dev/null; then
    err "another runtime operation holds the lock (pid ${holder}, $(cat "${LOCK_DIR}/owner" 2>/dev/null || echo '?')); refusing to act"
    return 1
  fi
  warn "reclaiming stale lock from dead pid ${holder:-unknown}"
  rm -rf "${LOCK_DIR}"
  mkdir "${LOCK_DIR}"
  printf '%s' "$$" >"${LOCK_DIR}/pid"
  printf '%s' "${who}" >"${LOCK_DIR}/owner"
}

release_lock() { rm -rf "${LOCK_DIR}" 2>/dev/null || true; }

# --- Process discovery & ownership proof ---------------------------------

read_pid() { [ -f "${PID_FILE}" ] && cat "${PID_FILE}" 2>/dev/null || echo ""; }

pid_alive() { local p="$1"; [ -n "${p}" ] && kill -0 "${p}" 2>/dev/null; }

# Full command line of a pid (empty if gone).
_proc_cmd() { ps -o command= -p "$1" 2>/dev/null || echo ""; }

# Is this pid OUR managed supervisor? We proved it at start time by writing
# the pid file ourselves AND we re-verify the command line still matches the
# supervisor for this worktree. This is what prevents us from ever killing
# an unrelated process that merely reused a recycled pid.
is_managed_supervisor() {
  local p="$1"
  pid_alive "${p}" || return 1
  local cmd
  cmd="$(_proc_cmd "${p}")"
  case "${cmd}" in
    *runtime/supervise.sh*"${J4P_RT_WORKTREE}"*) return 0 ;;
    *supervise.sh*) case "${cmd}" in *"${J4P_RT_WORKTREE}"*) return 0 ;; esac ;;
  esac
  return 1
}

# The pid currently LISTENING on a tcp port, or empty. Read-only.
pid_on_port() {
  local port="$1"
  lsof -nP -iTCP:"${port}" -sTCP:LISTEN -t 2>/dev/null | head -n1 || echo ""
}

# Working directory of a pid (best effort, read-only).
proc_cwd() {
  lsof -a -p "$1" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n1 || echo ""
}

# Is the process on our frontend port one WE recognise as ours (our managed
# supervisor's child vite running from our worktree)? Returns 0 if ours.
port_is_ours() {
  local port="$1" holder
  holder="$(pid_on_port "${port}")"
  [ -z "${holder}" ] && return 1
  local cwd
  cwd="$(proc_cwd "${holder}")"
  case "${cwd}" in "$(FRONTEND_DIR)"*) return 0 ;; esac
  return 1
}

# --- git verification (read-only) ----------------------------------------

worktree_branch() {
  git -C "${J4P_RT_WORKTREE}" rev-parse --abbrev-ref HEAD 2>/dev/null || echo ""
}
worktree_sha() {
  git -C "${J4P_RT_WORKTREE}" rev-parse HEAD 2>/dev/null || echo ""
}

verify_branch() {
  local actual
  actual="$(worktree_branch)"
  if [ "${actual}" != "${J4P_RT_EXPECTED_BRANCH}" ]; then
    err "branch mismatch: worktree ${J4P_RT_WORKTREE} is on '${actual}', expected '${J4P_RT_EXPECTED_BRANCH}'"
    return 1
  fi
  return 0
}

# --- Health checks (cheap, local, read-only; no paid AWS) ----------------

http_code() {
  local url="$1" timeout="${2:-3}"
  curl -s -o /dev/null -w '%{http_code}' --max-time "${timeout}" "${url}" 2>/dev/null || echo "000"
}

frontend_url() { printf 'http://%s:%s' "${J4P_RT_FRONTEND_HOST}" "${J4P_RT_FRONTEND_PORT}"; }

frontend_up() { [ "$(http_code "$(frontend_url)/")" = "200" ]; }

tcp_open() {
  local host="$1" port="$2"
  (exec 3<>"/dev/tcp/${host}/${port}") 2>/dev/null && { exec 3>&- 3<&-; return 0; } || return 1
}
