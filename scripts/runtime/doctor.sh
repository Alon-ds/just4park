#!/usr/bin/env bash
# Health monitor and safe auto-recovery for the Just4Park local runtime.
#
# Checks (all cheap and local; NO paid AWS routing calls are ever made):
#   - frontend on the canonical port
#   - each backend THROUGH the live proxy (the real user path)
#   - PostgreSQL reachability (TCP only; never reset, never volume-touched)
#   - AWS routing key file presence + expiry metadata (read-only)
#   - GIS freshness (log mtime, read-only)
#   - auth endpoint reachability (no credentials, no sessions created)
#   - proxy / stale-revision / conflicting-process detection
#
# Flags:
#   --recover   recover the managed frontend if it is down/hung. It only
#               restarts the frontend WE manage; it reports (never restarts)
#               backends, and never resets Postgres, deletes volumes or
#               regenerates credentials.
#   --quiet     print only the final summary line.
#
# Exit code = number of failed checks (0 = all healthy).
# shellcheck shell=bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

RECOVER=0; QUIET=0
for a in "$@"; do
  case "${a}" in
    --recover) RECOVER=1 ;;
    --quiet)   QUIET=1 ;;
  esac
done

FAIL=0; WARNN=0
ok()   { [ "${QUIET}" -eq 1 ] || printf '  [ OK ]  %s\n' "$*"; }
bad()  { printf '  [FAIL]  %s\n' "$*" >&2; FAIL=$((FAIL + 1)); }
note() { [ "${QUIET}" -eq 1 ] || printf '  [warn]  %s\n' "$*"; WARNN=$((WARNN + 1)); }

[ "${QUIET}" -eq 1 ] || echo "Just4Park runtime doctor  ($(date -u +%Y-%m-%dT%H:%M:%SZ))"

# --- Branch / worktree ----------------------------------------------------
if [ "$(worktree_branch)" = "${J4P_RT_EXPECTED_BRANCH}" ]; then
  ok "worktree on expected branch ${J4P_RT_EXPECTED_BRANCH}"
else
  bad "branch mismatch: on '$(worktree_branch)', expected '${J4P_RT_EXPECTED_BRANCH}'"
fi

# --- Conflicting / duplicate processes -----------------------------------
dupes="$(pgrep -f "vite .*--port ${J4P_RT_FRONTEND_PORT}" 2>/dev/null | wc -l | tr -d ' ')"
if [ "${dupes:-0}" -gt 1 ]; then
  note "more than one vite process references port ${J4P_RT_FRONTEND_PORT} (count=${dupes}); investigate conflicting runtimes"
fi
holder="$(pid_on_port "${J4P_RT_FRONTEND_PORT}")"
if [ -n "${holder}" ] && ! port_is_ours "${J4P_RT_FRONTEND_PORT}"; then
  note "port ${J4P_RT_FRONTEND_PORT} held by a process not from our worktree (pid ${holder}, cwd=$(proc_cwd "${holder}"))"
fi

# --- Frontend -------------------------------------------------------------
if frontend_up; then
  ok "frontend serving at $(frontend_url)/"
else
  bad "frontend not serving ($(http_code "$(frontend_url)/")) at $(frontend_url)/"
fi

# --- Backends through the live proxy -------------------------------------
read -r -a _prefixes <<<"${J4P_RT_BACKEND_PREFIXES}"
read -r -a _bases <<<"${J4P_RT_BACKEND_BASE_PORTS}"
i=0
for prefix in "${_prefixes[@]}"; do
  base="${_bases[${i}]:-}"; i=$((i + 1))
  proxied="$(frontend_url)${prefix}/health"
  code="$(http_code "${proxied}")"
  if [ "${code}" = "200" ]; then
    ok "backend ${prefix} healthy via proxy (-> :$((base + J4P_RT_BACKEND_PORT_OFFSET)))"
  elif [ "${code}" = "401" ] || [ "${code}" = "403" ]; then
    ok "backend ${prefix} reachable via proxy (auth-gated ${code})"
  else
    bad "backend ${prefix} unhealthy via proxy (HTTP ${code}; offset ${J4P_RT_BACKEND_PORT_OFFSET} -> :$((base + J4P_RT_BACKEND_PORT_OFFSET)))"
  fi
done

# --- PostgreSQL (TCP only) -----------------------------------------------
if tcp_open "${J4P_RT_DB_HOST}" "${J4P_RT_DB_PORT}"; then
  ok "postgres reachable at ${J4P_RT_DB_HOST}:${J4P_RT_DB_PORT} (read-only probe)"
else
  bad "postgres not reachable at ${J4P_RT_DB_HOST}:${J4P_RT_DB_PORT}"
fi

# --- Auth endpoint reachability (no credentials) -------------------------
auth_code="$(http_code "$(frontend_url)/api/users/auth/me")"
case "${auth_code}" in
  200|401|403) ok "auth path reachable via proxy (HTTP ${auth_code}, no session created)" ;;
  *) bad "auth path not reachable via proxy (HTTP ${auth_code})" ;;
esac

# --- AWS routing key (read-only; never regenerated) ----------------------
if [ -n "${J4P_RT_AWS_KEY_FILE}" ]; then
  if [ -f "${J4P_RT_AWS_KEY_FILE}" ]; then
    ok "AWS routing key file present (${J4P_RT_AWS_KEY_FILE})"
    if [ -n "${J4P_RT_AWS_KEY_EXPIRY_FILE}" ] && [ -f "${J4P_RT_AWS_KEY_EXPIRY_FILE}" ]; then
      note "AWS key expiry metadata: $(tr -d '\n' <"${J4P_RT_AWS_KEY_EXPIRY_FILE}" 2>/dev/null | head -c 120)"
    fi
  else
    bad "AWS routing key file missing (${J4P_RT_AWS_KEY_FILE})"
  fi
else
  note "AWS routing key file not configured; skipping (no paid calls made)"
fi

# --- GIS freshness (read-only log mtime) ---------------------------------
gis_log="$(ls -t "${J4P_RT_LOG_DIR}"/gis*.log "${HOME}/.just4park-backups/gis_poller_stdout.log" 2>/dev/null | head -n1 || echo "")"
if [ -n "${gis_log}" ] && [ -f "${gis_log}" ]; then
  now="$(date +%s)"; mtime="$(stat -f %m "${gis_log}" 2>/dev/null || echo "${now}")"
  age=$((now - mtime))
  if [ "${age}" -le "${J4P_RT_GIS_MAX_AGE_SECONDS}" ]; then
    ok "GIS poller log fresh (${age}s old)"
  else
    note "GIS poller log stale (${age}s old > ${J4P_RT_GIS_MAX_AGE_SECONDS}s): ${gis_log}"
  fi
else
  note "no GIS poller log found; freshness unknown (not a managed service)"
fi

# --- Stale source revision -----------------------------------------------
if [ -f "${STARTED_SHA_FILE}" ]; then
  started="$(cat "${STARTED_SHA_FILE}")"; current="$(worktree_sha)"
  [ "${started}" = "${current}" ] && ok "serving current revision (${current:0:8})" \
    || note "serving stale revision (${started:0:8}; worktree now ${current:0:8})"
fi

# --- Recovery (frontend only; never backends/DB/volumes/creds) -----------
if [ "${RECOVER}" -eq 1 ]; then
  if ! frontend_up; then
    pid="$(read_pid)"
    if [ -n "${holder}" ] && ! port_is_ours "${J4P_RT_FRONTEND_PORT}"; then
      err "cannot recover: port ${J4P_RT_FRONTEND_PORT} held by unrelated pid ${holder}; refusing to terminate it"
    else
      log "recovery: (re)starting managed frontend"
      bash "${RUNTIME_DIR}/start.sh" || true
    fi
  else
    [ "${QUIET}" -eq 1 ] || log "recovery requested but frontend already healthy; no action"
  fi
fi

echo "summary: ${FAIL} failed, ${WARNN} warnings ($(frontend_up && echo 'website UP' || echo 'website DOWN'))"
exit "${FAIL}"
