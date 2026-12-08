#!/usr/bin/env bash
# Install (or uninstall) the macOS launchd agents for the Just4Park runtime.
#
# Installs two user LaunchAgents:
#   <label>          - keeps the supervisor (and thus the website) alive at
#                      login and across crashes/reboots, with throttling so a
#                      failing build cannot hot-loop.
#   <label>.monitor  - runs `doctor.sh --recover --quiet` on an interval as a
#                      cheap safety net (recovers only the managed frontend;
#                      never backends, Postgres, volumes or credentials).
#
# Usage:
#   install-launchagent.sh install    (default)
#   install-launchagent.sh uninstall
#
# It does not pull/merge/reset git and does not start anything destructive.
# shellcheck shell=bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

ACTION="${1:-install}"
LA_DIR="${HOME}/Library/LaunchAgents"
LABEL="${J4P_RT_LAUNCHD_LABEL}"
MON_LABEL="${LABEL}.monitor"
PLIST="${LA_DIR}/${LABEL}.plist"
MON_PLIST="${LA_DIR}/${MON_LABEL}.plist"
DOMAIN="gui/$(id -u)"

uninstall() {
  for lbl in "${MON_LABEL}" "${LABEL}"; do
    launchctl bootout "${DOMAIN}/${lbl}" 2>/dev/null || true
  done
  rm -f "${PLIST}" "${MON_PLIST}"
  log "uninstalled launchd agents ${LABEL} and ${MON_LABEL}"
}

[ "${ACTION}" = "uninstall" ] && { uninstall; exit 0; }

mkdir -p "${LA_DIR}"

cat >"${PLIST}" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>${RUNTIME_DIR}/supervise.sh</string>
  </array>
  <key>WorkingDirectory</key><string>${REPO_ROOT}</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>${SUPERVISOR_LOG}</string>
  <key>StandardErrorPath</key><string>${SUPERVISOR_LOG}</string>
  <key>ProcessType</key><string>Interactive</string>
</dict>
</plist>
PLIST

cat >"${MON_PLIST}" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>${MON_LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>${RUNTIME_DIR}/doctor.sh</string>
    <string>--recover</string>
    <string>--quiet</string>
  </array>
  <key>WorkingDirectory</key><string>${REPO_ROOT}</string>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>60</integer>
  <key>StandardOutPath</key><string>${J4P_RT_LOG_DIR}/monitor.log</string>
  <key>StandardErrorPath</key><string>${J4P_RT_LOG_DIR}/monitor.log</string>
</dict>
</plist>
PLIST

# (Re)load both agents under the modern bootstrap API, falling back to load.
for pair in "${LABEL}:${PLIST}" "${MON_LABEL}:${MON_PLIST}"; do
  lbl="${pair%%:*}"; file="${pair##*:}"
  launchctl bootout "${DOMAIN}/${lbl}" 2>/dev/null || true
  launchctl bootstrap "${DOMAIN}" "${file}" 2>/dev/null \
    || launchctl load -w "${file}" 2>/dev/null \
    || warn "could not bootstrap ${lbl}; load it manually: launchctl bootstrap ${DOMAIN} ${file}"
done

log "installed launchd agents:"
log "  supervisor : ${PLIST}"
log "  monitor    : ${MON_PLIST}"
log "the website will now start at login and recover automatically."
log "verify with: scripts/runtime/status.sh"
