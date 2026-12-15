#!/bin/bash
# Install a per-user credential refresh agent for the local routing container.
set -euo pipefail
umask 077

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROUTING_DIR="${HOME}/.aws/just4park-routing"
LAUNCH_AGENTS="${HOME}/Library/LaunchAgents"
LABEL="com.just4park.routing-credentials"
PLIST_PATH="${LAUNCH_AGENTS}/${LABEL}.plist"
PYTHON="$(command -v python3)"

mkdir -p "${ROUTING_DIR}" "${LAUNCH_AGENTS}"
chmod 700 "${ROUTING_DIR}"
TEMP_PLIST="$(mktemp "${LAUNCH_AGENTS}/.${LABEL}.XXXXXX")"
trap 'rm -f "${TEMP_PLIST}"' EXIT

"${PYTHON}" - "${TEMP_PLIST}" "${PYTHON}" "${ROOT_DIR}/scripts/refresh_aws_routing_credentials.py" "${ROUTING_DIR}" <<'PY'
import os
import plistlib
import sys

target, python, refresh_script, routing_dir = sys.argv[1:]
label = "com.just4park.routing-credentials"
payload = {
    "Label": label,
    "ProgramArguments": [python, refresh_script, "--directory", routing_dir, "--profile", "default"],
    "EnvironmentVariables": {
        "HOME": os.path.expanduser("~"),
        "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
    },
    "RunAtLoad": True,
    "StartInterval": 300,
    "ThrottleInterval": 60,
    "Umask": 63,
    "StandardOutPath": os.path.join(routing_dir, "credential-refresh.log"),
    "StandardErrorPath": os.path.join(routing_dir, "credential-refresh.log"),
}
with open(target, "wb") as stream:
    plistlib.dump(payload, stream)
os.chmod(target, 0o600)
PY

mv -f "${TEMP_PLIST}" "${PLIST_PATH}"
trap - EXIT

DOMAIN="gui/$(id -u)"
if launchctl print "${DOMAIN}/${LABEL}" >/dev/null 2>&1; then
  launchctl bootout "${DOMAIN}/${LABEL}"
fi
launchctl bootstrap "${DOMAIN}" "${PLIST_PATH}"
launchctl print "${DOMAIN}/${LABEL}" >/dev/null
echo "Installed ${LABEL}; refresh interval is 5 minutes with bounded retry backoff."
