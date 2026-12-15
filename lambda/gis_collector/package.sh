#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 /absolute/path/to/gis-collector.zip" >&2
  exit 2
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
output_path="$1"
mkdir -p "$(dirname "$output_path")"
build_dir="$(mktemp -d "${TMPDIR:-/tmp}/just4park-gis-collector.XXXXXX")"
trap 'rm -rf "$build_dir"' EXIT

uv pip install \
  --target "$build_dir/package" \
  --python-version 3.12 \
  --python-platform x86_64-manylinux_2_28 \
  --only-binary=:all: \
  --require-hashes \
  -r "$script_dir/requirements.lock"
cp "$script_dir/handler.py" "$build_dir/package/handler.py"
cp "$script_dir/tariff_reconciliation.py" "$build_dir/package/tariff_reconciliation.py"
(
  cd "$build_dir/package"
  zip -q -r "$output_path" . -x '*/__pycache__/*' '*.pyc'
)
echo "built Lambda package: $output_path"
