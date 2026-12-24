#!/bin/bash
set -euo pipefail

# Only run in Claude Code cloud sessions
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-.}"

# --- Frontend (npm) ---
fe_hashes=frontend/node_modules/.session-start.sha256
if ! sha256sum --check --status "$fe_hashes" 2>/dev/null; then
  rm -f "$fe_hashes"
  (cd frontend && npm install)
  sha256sum \
    .claude/hooks/session-start.sh \
    frontend/package.json \
    frontend/package-lock.json \
    > "$fe_hashes" || rm -f "$fe_hashes"
fi

# --- Python backend ---
pyhashes="$(python3 -I -c 'import sysconfig; print(sysconfig.get_path("purelib"))')/.session-start.sha256"
if ! sha256sum --check --status "$pyhashes" 2>/dev/null; then
  rm -f "$pyhashes"
  python3 -m pip install --quiet -e '.[dev]'
  sha256sum \
    .claude/hooks/session-start.sh \
    pyproject.toml \
    > "$pyhashes" || rm -f "$pyhashes"
fi
