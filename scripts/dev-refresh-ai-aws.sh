#!/usr/bin/env bash
# Dev only. Keeps the local ai-service container supplied with live AWS credentials.
#
# `aws login` / SSO credentials last about 15 minutes and the container cannot refresh them (it has no AWS
# config), so voice transcription and interpretation start failing with ExpiredToken. This loop asks the host
# CLI for the current credentials every INTERVAL seconds and recreates ONLY ai-service when they have changed.
# Secrets are passed through the environment and are never printed or written to disk.
#
# Usage:  scripts/dev-refresh-ai-aws.sh            (foreground; Ctrl-C to stop)
#         INTERVAL=30 AWS_PROFILE_NAME=default scripts/dev-refresh-ai-aws.sh
set -u
cd "$(dirname "$0")/.." || exit 1
PROFILE="${AWS_PROFILE_NAME:-default}"
INTERVAL="${INTERVAL:-60}"
last=""

while true; do
  if raw="$(aws configure export-credentials --profile "$PROFILE" --format process 2>/dev/null)" && [ -n "$raw" ]; then
    # One export gives both the expiry (to detect a new session) and the variables (never echoed).
    exports="$(printf '%s' "$raw" | python3 -c '
import json, shlex, sys
d = json.load(sys.stdin)
print("export AWS_ACCESS_KEY_ID=" + shlex.quote(d["AccessKeyId"]))
print("export AWS_SECRET_ACCESS_KEY=" + shlex.quote(d["SecretAccessKey"]))
print("export AWS_SESSION_TOKEN=" + shlex.quote(d.get("SessionToken", "")))
print("export J4P_CRED_EXPIRY=" + shlex.quote(d.get("Expiration", "static")))
')"
    eval "$exports"
    if [ "${J4P_CRED_EXPIRY:-}" != "$last" ]; then
      if docker compose up -d --no-deps --no-build ai-service >/dev/null 2>&1; then
        last="$J4P_CRED_EXPIRY"
        echo "$(date '+%H:%M:%S') ai-service now uses credentials expiring $last"
      else
        echo "$(date '+%H:%M:%S') docker compose failed; will retry"
      fi
    fi
    unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN J4P_CRED_EXPIRY
  else
    echo "$(date '+%H:%M:%S') could not read credentials for profile $PROFILE (run: aws login)"
  fi
  sleep "$INTERVAL"
done
