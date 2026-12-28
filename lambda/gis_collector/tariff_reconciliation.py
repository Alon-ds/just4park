"""Deterministic monthly GIS tariff snapshots with change detection.

The caller supplies the current normalized cycle and the preceding month state.
Only changed lot fingerprints are emitted; each emitted row carries the source
cycle and source timestamps needed for append-only version history.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
from typing import Any

TARIFF_FIELDS = (
    "tariff_day",
    "tariff_day_text",
    "tariff_day_window",
    "tariff_night",
    "tariff_night_text",
    "tariff_night_window",
    "tariff_daily",
    "tariff_daily_text",
    "tariff_daily_window",
    "tariff_monthly_day_text",
    "tariff_monthly_day_window",
    "tariff_monthly_night_text",
    "tariff_monthly_night_window",
    "tariff_notes",
    "source_imported_at",
)


def monthly_snapshot_key(refresh_month: str, cycle_id: str) -> str:
    """The S3 key of the monthly tariff snapshot for a month (YYYY-MM) and a cycle. The month and
    the cycle id are checked.
    """
    if len(refresh_month) != 7 or refresh_month[4] != "-":
        raise ValueError("refresh_month must use YYYY-MM format")
    year, month = refresh_month.split("-", 1)
    if not year.isdigit() or not month.isdigit() or not 1 <= int(month) <= 12:
        raise ValueError("refresh_month must use YYYY-MM format")
    if not cycle_id or "/" in cycle_id:
        raise ValueError("cycle_id must be a non-empty path-safe identifier")
    return f"analytics/gis-tariffs/year={year}/month={month}/cycle_id={cycle_id}.json.gz"


def monthly_snapshot_bytes(refresh_month: str, changes: list[dict[str, Any]]) -> bytes:
    """The monthly snapshot as gzip-compressed JSON with a fixed form, so the same changes always
    give the same bytes.
    """
    payload = json.dumps(
        {"schema_version": 1, "refresh_month": refresh_month, "changes": changes},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as stream:
        stream.write(payload)
    return output.getvalue()


def tariff_fingerprint(record: dict[str, Any]) -> str:
    """SHA-256 of a lot's tariff fields. A lot's tariff counts as changed when this value changes."""
    evidence = {field: record.get(field) for field in TARIFF_FIELDS}
    encoded = json.dumps(
        evidence, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_monthly_tariff_changes(
    *,
    records: list[dict[str, Any]],
    previous_by_lot: dict[str, dict[str, Any]],
    cycle_id: str,
    scheduled_at: str,
    fetched_at: str,
    refresh_month: str,
) -> list[dict[str, Any]]:
    """Return changed tariff evidence once per lot/fingerprint/month source cycle."""
    if len(refresh_month) != 7 or refresh_month[4] != "-":
        raise ValueError("refresh_month must use YYYY-MM format")
    if scheduled_at[:7] != refresh_month or fetched_at[:7] != refresh_month:
        raise ValueError("cycle timestamps must fall within refresh_month")
    emitted: list[dict[str, Any]] = []
    seen: set[str] = set()
    for record in records:
        lot_id = str(record.get("lot_id") or "")
        if not lot_id or lot_id in seen:
            raise ValueError("records must contain unique non-empty lot_id values")
        seen.add(lot_id)
        fingerprint = tariff_fingerprint(record)
        previous = previous_by_lot.get(lot_id)
        if previous and previous.get("fingerprint") == fingerprint:
            continue
        emitted.append(
            {
                "schema_version": 1,
                "refresh_month": refresh_month,
                "lot_source_id": lot_id,
                "fingerprint": fingerprint,
                "collection_cycle_id": cycle_id,
                "scheduled_at": scheduled_at,
                "fetched_at": fetched_at,
                "source_imported_at": record.get("source_imported_at"),
                "tariff": {field: record.get(field) for field in TARIFF_FIELDS},
            }
        )
    return emitted
