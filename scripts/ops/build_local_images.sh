#!/usr/bin/env bash
set -euo pipefail

if [[ -n "$(git status --porcelain)" ]]; then
  echo "Refusing to label images from a dirty worktree." >&2
  exit 1
fi

export JUST4PARK_SOURCE_REVISION="$(git rev-parse HEAD)"
exec docker compose build "$@"
