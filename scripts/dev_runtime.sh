#!/usr/bin/env bash
set -euo pipefail

repo_root="$(git rev-parse --show-toplevel 2>/dev/null || true)"
script_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [[ -z "$repo_root" || "$repo_root" != "$script_root" ]]; then
  echo "Run this command from the just4park repository." >&2
  exit 2
fi

branch="$(git -C "$repo_root" branch --show-current)"
if [[ "$branch" != "devloper" ]]; then
  echo "The local runtime is restricted to branch devloper (current: $branch)." >&2
  exit 2
fi

action="${1:-}"
case "$action" in
  up)
    revision="$(git -C "$repo_root" rev-parse --short HEAD)"
    if [[ -n "$(git -C "$repo_root" status --porcelain)" ]]; then
      revision="${revision}-dirty"
    fi
    export JUST4PARK_SOURCE_REVISION="$revision"
    exec docker compose --project-name just4park up -d --build
    ;;
  ps)
    exec docker compose --project-name just4park ps --all
    ;;
  migrate)
    export JUST4PARK_DATABASE_CLASS=development
    exec "$repo_root/.venv/bin/alembic" upgrade head
    ;;
  stop)
    exec docker compose --project-name just4park stop
    ;;
  *)
    echo "Usage: scripts/dev_runtime.sh {up|ps|migrate|stop}" >&2
    exit 2
    ;;
esac
