#!/bin/sh
set -eu

LOCKFILE=/app/package-lock.json
MARKER=/app/node_modules/.just4park-package-lock.sha256
current_checksum="$(sha256sum "$LOCKFILE" | awk '{print $1}')"
installed_checksum=""
if [ -f "$MARKER" ]; then installed_checksum="$(cat "$MARKER")"; fi

if [ "$current_checksum" != "$installed_checksum" ] || [ ! -f /app/node_modules/maplibre-gl/dist/maplibre-gl.css ]; then
  echo "[just4park] synchronizing frontend dependencies"
  npm ci
  printf '%s\n' "$current_checksum" > "$MARKER"
else
  echo "[just4park] frontend dependencies are synchronized"
fi

exec "$@"
