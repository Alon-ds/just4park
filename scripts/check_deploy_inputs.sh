#!/usr/bin/env bash
# Validate deployment inputs without printing credentials.
set -euo pipefail

if [[ "${GITHUB_REF:-}" != "refs/heads/main-1" ]]; then
  echo "::error::Deployments must originate from main-1." >&2
  exit 1
fi
if ! [[ "${DEPLOY_SHA:-}" =~ ^[0-9a-f]{40}$ ]]; then
  echo "::error::DEPLOY_SHA must be a 40-character lowercase hexadecimal commit SHA." >&2
  exit 1
fi

missing=()
for name in EC2_HOST EC2_USER EC2_SSH_KEY EC2_KNOWN_HOSTS; do
  if [[ -z "${!name:-}" ]]; then
    missing+=("$name")
  fi
done
if (( ${#missing[@]} )); then
  printf '::error::Missing required deployment secrets: %s\n' "${missing[*]}" >&2
  exit 1
fi

echo "Deployment prerequisites validated."
