#!/usr/bin/env bash
# Show the managed runtime status: supervisor, frontend, branch, offset,
# stale-revision check. Read-only. Exit 0 if the site is serving, else 1.
# shellcheck shell=bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

pid="$(read_pid)"
echo "Just4Park runtime status  ($(date -u +%Y-%m-%dT%H:%M:%SZ))"
echo "  worktree        : ${J4P_RT_WORKTREE}"
echo "  expected branch : ${J4P_RT_EXPECTED_BRANCH}"
echo "  actual branch   : $(worktree_branch)"
echo "  frontend        : $(frontend_url)/"
echo "  backend offset  : ${J4P_RT_BACKEND_PORT_OFFSET}"

if is_managed_supervisor "${pid}"; then
  echo "  supervisor      : RUNNING (managed, pid ${pid})"
else
  holder="$(pid_on_port "${J4P_RT_FRONTEND_PORT}")"
  if [ -n "${holder}" ]; then
    if port_is_ours "${J4P_RT_FRONTEND_PORT}"; then
      echo "  supervisor      : UNMANAGED frontend from our worktree on the port (pid ${holder})"
    else
      echo "  supervisor      : FOREIGN process on the port (pid ${holder}, cwd=$(proc_cwd "${holder}"))"
    fi
  else
    echo "  supervisor      : NOT RUNNING"
  fi
fi

if frontend_up; then
  echo "  website         : UP (HTTP 200)"
  rc=0
else
  echo "  website         : DOWN ($(http_code "$(frontend_url)/"))"
  rc=1
fi

# Stale source revision check.
if [ -f "${STARTED_SHA_FILE}" ]; then
  started="$(cat "${STARTED_SHA_FILE}")"
  current="$(worktree_sha)"
  if [ "${started}" != "${current}" ]; then
    echo "  source revision : STALE (serving ${started:0:8}, worktree now ${current:0:8}) - restart to pick up changes"
  else
    echo "  source revision : current (${current:0:8})"
  fi
fi

echo "  logs            : ${FRONTEND_LOG}"
echo "                    ${SUPERVISOR_LOG}"
exit "${rc}"
