#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-$HOME/.just4park-backups}"
CONTAINER="${BACKUP_CONTAINER:-just4park-recovered-postgres-1}"
DB="${BACKUP_DB:-just4park}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"

mkdir -p "$BACKUP_DIR"

TIMESTAMP=$(date -u +%Y%m%dT%H%M%SZ)
DUMP_FILE="$BACKUP_DIR/${DB}_${TIMESTAMP}.sql.gz"
MANIFEST_FILE="$DUMP_FILE.manifest.json"

echo "Backing up $DB from $CONTAINER..."

docker exec "$CONTAINER" pg_dump -U postgres -d "$DB" --no-owner --no-acl \
  | gzip > "$DUMP_FILE"

SHA=$(shasum -a 256 "$DUMP_FILE" | cut -d' ' -f1)
SIZE=$(stat -f%z "$DUMP_FILE" 2>/dev/null || stat -c%s "$DUMP_FILE")

LOTS=$(docker exec "$CONTAINER" psql -U postgres -d "$DB" -tA \
  -c "SELECT COUNT(*) FROM public_lots;")
SNAPSHOTS=$(docker exec "$CONTAINER" psql -U postgres -d "$DB" -tA \
  -c "SELECT COUNT(*) FROM occupancy_snapshots;")

cat > "$MANIFEST_FILE" <<MANIFEST
{
  "database": "$DB",
  "container": "$CONTAINER",
  "timestamp": "$TIMESTAMP",
  "sha256": "$SHA",
  "size_bytes": $SIZE,
  "public_lots": $LOTS,
  "occupancy_snapshots": $SNAPSHOTS,
  "retention_days": $RETENTION_DAYS
}
MANIFEST

echo "Backup: $DUMP_FILE"
echo "SHA256: $SHA"
echo "Lots: $LOTS, Snapshots: $SNAPSHOTS"

# Prune old backups beyond retention
find "$BACKUP_DIR" -name "${DB}_*.sql.gz" -mtime +${RETENTION_DAYS} -exec rm -v {} \;
find "$BACKUP_DIR" -name "${DB}_*.sql.gz.manifest.json" -mtime +${RETENTION_DAYS} -exec rm -v {} \;

echo "Backup complete."
