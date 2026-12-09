"""Reproducibly consolidate protected Just4Park occupancy exports into analysis CSV.

The custom PostgreSQL archive must first be extracted read-only with pg_restore to
the COPY text format. Original sources are never modified and no database is opened.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("Asia/Jerusalem")
LABELS = {"AVAILABLE": 1, "LIMITED": 1, "FULL": 0}
COPY_HEADER = re.compile(r"^COPY public\.occupancy_snapshots \((.+)\) FROM stdin;$")
OUTPUT_COLUMNS = (
    "canonical_lot_id",
    "source_lot_id",
    "source",
    "observed_at",
    "fetched_at",
    "local_date",
    "local_hour",
    "local_weekday",
    "status",
    "binary_target",
    "source_revision",
    "provenance_class",
    "observation_age",
    "source_dataset",
    "feature_eligible",
    "outcome_label_eligible",
    "training_eligible",
    "quality_flags",
    "source_datasets",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _parse_copy_rows(stream: Iterable[str], dataset: str) -> Iterable[dict[str, str]]:
    columns: list[str] | None = None
    in_copy = False
    for line in stream:
        line = line.rstrip("\r\n")
        if not in_copy:
            match = COPY_HEADER.match(line)
            if match:
                columns = [column.strip() for column in match.group(1).split(",")]
                in_copy = True
            continue
        if line == r"\.":
            in_copy = False
            continue
        values = line.split("\t")
        if columns is None or len(values) != len(columns):
            raise ValueError(f"malformed PostgreSQL COPY row in {dataset}")
        row = {
            key: ("" if value == r"\N" else value)
            for key, value in zip(columns, values, strict=True)
        }
        row["source_dataset"] = dataset
        yield row


def read_copy_file(path: Path, dataset: str) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as stream:
        return list(_parse_copy_rows(stream, dataset))


def read_sql_dump(path: Path, dataset: str) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        return list(_parse_copy_rows(stream, dataset))


def read_csv_export(path: Path, dataset: str) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        row["source_dataset"] = dataset
    return rows


def _timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else None


def consolidate(rows: Iterable[dict[str, str]]) -> tuple[list[dict[str, str]], dict[str, object]]:
    """Keep source identities, quarantine conflicts, and fail closed on provenance."""
    grouped: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    exact_records: set[tuple[str, ...]] = set()
    counts = Counter()
    lots: set[str] = set()
    for row in rows:
        counts["raw_rows"] += 1
        lot = (row.get("lot_id") or "").strip()
        observed = row.get("observed_at") or ""
        fetched = row.get("fetched_at") or ""
        source = row.get("source") or ""
        status = (row.get("status") or "").upper()
        if lot:
            lots.add(lot)
        if not observed:
            counts["missing_observed_at"] += 1
        if not fetched:
            counts["missing_fetched_at"] += 1
        observed_dt, fetched_dt = _timestamp(observed), _timestamp(fetched)
        if observed_dt and fetched_dt and observed_dt > fetched_dt:
            counts["observed_after_fetched"] += 1
        exact_key = (
            lot,
            observed,
            fetched,
            status,
            row.get("confidence", ""),
            source,
            row.get("free_spots", ""),
        )
        if exact_key in exact_records:
            counts["exact_duplicate_rows"] += 1
        exact_records.add(exact_key)
        if not lot or not observed or not source:
            counts["invalid_identity_rows"] += 1
            continue
        row = dict(row)
        row["status"] = status
        normalized_observed = observed_dt.isoformat() if observed_dt else observed
        grouped[(lot, normalized_observed, source)].append(row)

    output: list[dict[str, str]] = []
    quarantined = 0
    for (lot, observed, source), versions in sorted(grouped.items()):
        statuses = {row.get("status", "") for row in versions}
        if len(statuses) > 1:
            counts["conflicting_observation_identities"] += 1
            quarantined += 1
            chosen = min(
                versions,
                key=lambda row: (
                    _timestamp(row.get("fetched_at")) or datetime.max.replace(tzinfo=UTC),
                    row["source_dataset"],
                ),
            )
            status = "CONFLICT"
        else:
            chosen = min(
                versions,
                key=lambda row: (
                    0 if row.get("source_type") == "real_gis" else 1,
                    _timestamp(row.get("fetched_at")) or datetime.max.replace(tzinfo=UTC),
                    row["source_dataset"],
                ),
            )
            status = next(iter(statuses))
        observed_dt, fetched_dt = _timestamp(observed), _timestamp(chosen.get("fetched_at"))
        quality: list[str] = []
        valid_time = bool(observed_dt and fetched_dt and observed_dt <= fetched_dt)
        verified_source = chosen.get("source_type") == "real_gis"
        explicit_synthetic = chosen.get("source_type") == "synthetic" or bool(
            re.match(r"(?i)^(synthetic|syn[-_])", lot)
        )
        provenance_class = (
            "synthetic"
            if explicit_synthetic
            else "manifest_declared"
            if verified_source
            else "unverified"
            if chosen.get("source_dataset")
            else "unknown"
        )
        if not verified_source:
            quality.append("source_provenance_unverified")
        if status not in LABELS:
            quality.append("non_binary_status")
        if not valid_time:
            quality.append("invalid_or_missing_timestamp")
        if status == "CONFLICT":
            quality.append("conflicting_status_quarantined")
        source_lot = lot
        canonical = lot if re.fullmatch(r"tlv_[0-9]+", lot) else ""
        if not canonical:
            quality.append("provider_lot_identity_unverified")
        feature_eligible = valid_time and verified_source and status != "CONFLICT"
        label_eligible = status in LABELS and status != "CONFLICT"
        train_eligible = feature_eligible and label_eligible
        local = observed_dt.astimezone(LOCAL) if observed_dt else None
        age = (fetched_dt - observed_dt).total_seconds() if fetched_dt and observed_dt else None
        datasets = sorted({row["source_dataset"] for row in versions})
        out = {
            "canonical_lot_id": canonical,
            "source_lot_id": source_lot,
            "source": source,
            "observed_at": observed_dt.isoformat() if observed_dt else observed,
            "fetched_at": fetched_dt.isoformat() if fetched_dt else chosen.get("fetched_at", ""),
            "local_date": local.date().isoformat() if local else "",
            "local_hour": str(local.hour) if local else "",
            "local_weekday": str(local.weekday()) if local else "",
            "status": status,
            "binary_target": str(LABELS[status]) if status in LABELS else "",
            "source_revision": "",
            "provenance_class": provenance_class,
            "observation_age": str(age) if age is not None else "",
            "source_dataset": chosen["source_dataset"],
            "feature_eligible": str(feature_eligible).lower(),
            "outcome_label_eligible": str(label_eligible).lower(),
            "training_eligible": str(train_eligible).lower(),
            "quality_flags": ";".join(quality),
            "source_datasets": ";".join(datasets),
        }
        output.append(out)
    counts["logical_observation_identities"] = len(grouped)
    counts["quarantined_conflicts"] = quarantined
    counts["supported_source_lots"] = len(lots)
    counts["candidate_labeled_observations"] = sum(
        row["outcome_label_eligible"] == "true" for row in output
    )
    counts["asof_feature_eligible_records"] = sum(
        row["feature_eligible"] == "true" for row in output
    )
    counts["training_eligible_records"] = sum(row["training_eligible"] == "true" for row in output)
    for provenance_class in (
        "independently_verified",
        "manifest_declared",
        "unverified",
        "synthetic",
        "unknown",
    ):
        counts[f"provenance_{provenance_class}"] = sum(
            row["provenance_class"] == provenance_class for row in output
        )
    return output, dict(counts)


def distribution_report(rows: list[dict[str, str]]) -> dict[str, object]:
    eligible = [row for row in rows if row["feature_eligible"] == "true"]
    by_day, by_hour, by_lot, by_status = Counter(), Counter(), Counter(), Counter()
    by_weekday = Counter()
    lot_times: dict[str, list[datetime]] = defaultdict(list)
    for row in rows:
        by_status[row["status"]] += 1
        by_lot[row["source_lot_id"]] += 1
        if row["local_date"]:
            by_day[row["local_date"]] += 1
        if row["local_hour"]:
            by_hour[int(row["local_hour"])] += 1
        if row["local_weekday"]:
            by_weekday[int(row["local_weekday"])] += 1
        observed = _timestamp(row["observed_at"])
        if observed:
            lot_times[row["source_lot_id"]].append(observed)
    binaries = [int(row["binary_target"]) for row in eligible if row["binary_target"] != ""]
    gaps: list[float] = []
    for times in lot_times.values():
        ordered = sorted(set(times))
        gaps.extend(
            (b - a).total_seconds() / 60 for a, b in zip(ordered, ordered[1:], strict=False)
        )
    return {
        "observations_per_local_day": dict(sorted(by_day.items())),
        "observations_per_local_hour": {str(key): by_hour[key] for key in range(24)},
        "observations_per_lot": dict(sorted(by_lot.items())),
        "status_distribution": dict(sorted(by_status.items())),
        "availability_rate_verified_source_binary_only": (
            sum(binaries) / len(binaries) if binaries else None
        ),
        "weekday_distribution_monday_zero": {str(key): by_weekday[key] for key in range(7)},
        "missing_weekdays_monday_zero": sorted(set(range(7)) - set(by_weekday)),
        "collection_gap_minutes": {
            "interval_count": len(gaps),
            "median": median(gaps) if gaps else None,
            "over_10_minutes": sum(gap > 10 for gap in gaps),
            "over_24_hours": sum(gap > 1440 for gap in gaps),
        },
        "lot_coverage": {
            lot: {
                "unique_observations": count,
                "first_observed_at": min(lot_times.get(lot, [])).isoformat()
                if lot_times.get(lot)
                else None,
                "last_observed_at": max(lot_times.get(lot, [])).isoformat()
                if lot_times.get(lot)
                else None,
                "local_dates": len(
                    {
                        row["local_date"]
                        for row in rows
                        if row["source_lot_id"] == lot and row["local_date"]
                    }
                ),
                "continuous_24_7_coverage_claimed": False,
            }
            for lot, count in sorted(by_lot.items())
        },
    }


def write_dataset(
    rows: list[dict[str, str]],
    report: dict[str, object],
    output_dir: Path,
    source_paths: dict[str, Path],
    counts: dict[str, object],
) -> None:
    output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    dataset_path = output_dir / "prediction_v3_consolidated_analysis.csv"
    with dataset_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    dataset_path.chmod(0o600)
    distribution_path = output_dir / "prediction_v3_distribution_report.json"
    distribution_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    distribution_path.chmod(0o600)
    manifest = {
        "dataset_version": "prediction-v3-consolidated-2",
        "feature_schema_version": "prediction-v3-asof-2",
        "asof_policy_version": "observed_at_le_fetched_at; source observation key lot_id+observed_at+source; earliest real_gis fetch wins",
        "row_counts": counts,
        "provenance_policy": {
            "independently_verified": "requires original provider payload or independently checkable provider record identity; no recovered source currently meets this threshold",
            "manifest_declared": "source_type=real_gis in source export metadata; declaration is not independently verified",
            "unverified": "recovered database/archive row with source dataset but no qualifying lineage declaration",
            "synthetic": "explicit synthetic source type or synthetic lot identifier",
            "unknown": "no source dataset evidence",
        },
        "dataset_rows": len(rows),
        "dataset_sha256": _sha256(dataset_path),
        "sources": {
            name: {"path": str(path), "sha256": _sha256(path)}
            for name, path in source_paths.items()
        },
        "date_range_local": [
            min(r["local_date"] for r in rows if r["local_date"]),
            max(r["local_date"] for r in rows if r["local_date"]),
        ]
        if rows
        else [],
        "supported_source_lots": sorted({row["source_lot_id"] for row in rows}),
        "source_revision": "not present in historical occupancy exports",
        "lot_mapping_limitation": "canonical_lot_id preserves tlv_{provider_code}; geographic metadata is not embedded in occupancy exports and was not used to assert identity across other namespaces",
        "exclusion_reasons": {
            "unknown_or_closed_outcome": sum(
                row["status"] in {"UNKNOWN", "CLOSED"} for row in rows
            ),
            "unverified_source_provenance": sum(
                "source_provenance_unverified" in row["quality_flags"] for row in rows
            ),
            "conflicting_observations": sum(
                "conflicting_status_quarantined" in row["quality_flags"] for row in rows
            ),
            "invalid_or_missing_timestamps": sum(
                "invalid_or_missing_timestamp" in row["quality_flags"] for row in rows
            ),
        },
        "missingness": {
            key: counts.get(key, 0)
            for key in ("missing_observed_at", "missing_fetched_at", "observed_after_fetched")
        },
        "synthetic_rows_included": 0,
        "historical_forecasts_included": 0,
    }
    manifest_path = output_dir / "prediction_v3_consolidated_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    manifest_path.chmod(0o600)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv-gzip", type=Path, required=True)
    parser.add_argument("--custom-copy", type=Path, required=True)
    parser.add_argument("--sql-a-gzip", type=Path, required=True)
    parser.add_argument("--sql-b-gzip", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    source_paths = {
        "historical_csv": args.csv_gzip,
        "dec8_custom_copy_extract": args.custom_copy,
        "dec6_sql_a": args.sql_a_gzip,
        "dec6_sql_b": args.sql_b_gzip,
    }
    raw_rows = (
        read_csv_export(args.csv_gzip, "historical_csv")
        + read_copy_file(args.custom_copy, "dec8_custom_dump")
        + read_sql_dump(args.sql_a_gzip, "dec6_sql_a")
        + read_sql_dump(args.sql_b_gzip, "dec6_sql_b")
    )
    rows, counts = consolidate(raw_rows)
    write_dataset(rows, distribution_report(rows), args.output_dir, source_paths, counts)
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
