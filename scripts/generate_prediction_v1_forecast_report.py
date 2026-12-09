"""Generate reproducible real-lot experimental V1 forecasts from snapshots and a model JSON."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from services.prediction_service.context import Event, event_activation
from services.prediction_service.registry import load_trusted_json_artifact
from services.prediction_service.v1 import HistoricalParkingModel, V1Prediction

DEFAULT_HORIZONS = (7, 14, 23, 27, 45, 60, 90, 120, 180, 360, 720, 1440, 2880)


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("report timestamps must include a timezone")
    return parsed


def _research_event_context(
    events: list[Event], lot: dict[str, Any], arrival_at: datetime, issue_at: datetime
) -> dict[str, object]:
    activations = [
        event_activation(event, arrival_at, float(lot["latitude"]), float(lot["longitude"]))
        for event in events
        if event.known_at <= issue_at
    ]
    active = [item for item in activations if item.activation == 1.0]
    nearest = min(activations, key=lambda item: item.distance_m, default=None)
    nearest_active = min(active, key=lambda item: item.distance_m, default=None)
    active_events = {
        event.event_key: event
        for event in events
        if event.known_at <= issue_at
        and event_activation(
            event, arrival_at, float(lot["latitude"]), float(lot["longitude"])
        ).activation
        == 1.0
    }
    attendance_values = [event.attendance for event in active_events.values()]
    expected_attendance = (
        sum(value for value in attendance_values if value is not None)
        if attendance_values and all(value is not None for value in attendance_values)
        else None
    )
    phase = None
    if nearest_active is not None:
        event = active_events[nearest_active.event_key]
        phase = (
            "pre"
            if arrival_at < event.starts_at
            else "post"
            if event.ends_at is not None and arrival_at >= event.ends_at
            else "during"
        )
    return {
        # The available plan covers three venues only. Empty event list is unknown coverage.
        "event_active": True if active else None,
        "active_event_count": len(active),
        "event_distance_m": nearest.distance_m if nearest is not None else None,
        "event_phase": phase,
        "event_source_coverage": "partial" if events else "unknown",
        "expected_event_attendance": expected_attendance,
        "event_impact_radius_m": (
            nearest_active.radius_m
            if nearest_active is not None
            else nearest.radius_m
            if nearest
            else None
        ),
        "closure_active": None,
        "access_restricted": None,
        "neighboring_available_count": None,
    }


def _label(probability: float | None) -> str:
    if probability is None:
        return "לא זמין"
    if probability >= 0.8:
        return "פנוי"
    if probability >= 0.5:
        return "פנוי מעט"
    if probability >= 0.2:
        return "כמעט מלא"
    return "מלא"


def forecast_rows(
    model: HistoricalParkingModel,
    lots: list[dict[str, Any]],
    *,
    events: list[Event] | None = None,
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
) -> list[dict[str, object]]:
    events = events or []
    rows: list[dict[str, object]] = []
    for lot in lots:
        issue_at = lot["issue_at"]
        if not isinstance(issue_at, datetime) or issue_at.tzinfo is None:
            raise ValueError("lot issue_at must be timezone-aware")
        for exact_horizon in horizons:
            arrival_at = issue_at + timedelta(minutes=exact_horizon)
            context = _research_event_context(events, lot, arrival_at, issue_at)
            prediction: V1Prediction = model.predict(
                lot_id=str(lot["lot_id"]),
                issue_at=issue_at,
                arrival_at=arrival_at,
                current_status=lot.get("current_status"),
                current_source=lot.get("current_source"),
                current_observed_at=lot.get("current_observed_at"),
                current_fetched_at=lot.get("current_fetched_at"),
                context=context,
            )
            rows.append(
                {
                    "lot_id": lot["lot_id"],
                    "lot_name": lot["name"],
                    "issue_at": issue_at.isoformat(),
                    "current_occupancy": lot.get("current_status"),
                    "current_source": lot.get("current_source"),
                    "provider_status_changed_at": (
                        lot.get("current_observed_at").isoformat()
                        if lot.get("current_observed_at")
                        else None
                    ),
                    "current_fetched_at": (
                        lot.get("current_fetched_at").isoformat()
                        if lot.get("current_fetched_at")
                        else None
                    ),
                    "exact_horizon_minutes": prediction.exact_horizon_minutes,
                    "rounded_horizon_minutes": prediction.rounded_horizon_minutes,
                    "actual_arrival_at": prediction.arrival_at.isoformat(),
                    "historical_probability": prediction.historical_probability,
                    "current_conditional_probability": prediction.current_conditional_probability,
                    "historical_weight": prediction.historical_weight,
                    "current_occupancy_weight": prediction.current_occupancy_weight,
                    "experimental_probability": prediction.base_probability,
                    "production_probability": None,
                    "experimental_label": _label(prediction.base_probability),
                    "serving_mode": "experimental",
                    "model_version": prediction.model_version,
                    "fallback_level": prediction.fallback_level,
                    "sample_count": prediction.sample_count,
                    "distinct_observation_days": prediction.distinct_observation_days,
                    "evidence_volume": prediction.evidence_volume,
                    "reliability": prediction.reliability,
                    "event_active": prediction.event_active,
                    "active_event_count": prediction.active_event_count,
                    "event_distance_m": prediction.event_distance_m,
                    "event_phase": prediction.event_phase,
                    "event_expected_attendance": prediction.expected_event_attendance,
                    "event_impact_radius_m": prediction.event_impact_radius_m,
                    "event_source_coverage": prediction.event_source_coverage,
                    "closure_active": prediction.closure_active,
                    "access_restricted": prediction.access_restricted,
                    "neighboring_available_count": prediction.neighboring_available_count,
                    "provenance_class": prediction.provenance_class,
                    "limitations": "; ".join(prediction.limitations),
                    "unavailable_reason": prediction.unavailable_reason,
                }
            )
    return rows


def load_event_plan(path: str | Path) -> list[Event]:
    latest: dict[str, Event] = {}
    with Path(path).open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            key = row["event_key"]
            if key in latest:
                continue
            starts_at = _parse_datetime(row["event_start"])
            ends_at = _parse_datetime(row["event_end"]) if row.get("event_end") else None
            attendance = int(row["attendance"]) if row.get("attendance") else None
            latest[key] = Event(
                key=key,
                known_at=_parse_datetime(row["schedule_retrieved_at"]),
                starts_at=starts_at,
                ends_at=ends_at,
                lat=float(row["venue_latitude"]),
                lon=float(row["venue_longitude"]),
                attendance=attendance,
                source_coverage_verified=True,
            )
    return list(latest.values())


def load_snapshots(path: str | Path) -> list[dict[str, Any]]:
    lots = []
    with Path(path).open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            lots.append(
                {
                    "issue_at": _parse_datetime(row["issue_at"]),
                    "lot_id": row["lot_id"],
                    "name": row["name"],
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                    "current_status": row["status"],
                    "current_observed_at": _parse_datetime(row["observed_at"]),
                    "current_fetched_at": _parse_datetime(row["fetched_at"]),
                    "current_source": row["source"],
                }
            )
    return lots


def generate_report(
    artifact_path: str | Path,
    artifact_sha256: str,
    snapshot_path: str | Path,
    output_path: str | Path,
    *,
    event_plan_path: str | Path | None = None,
) -> dict[str, object]:
    artifact_path = Path(artifact_path)
    payload = load_trusted_json_artifact(
        artifact_path,
        expected_sha256=artifact_sha256,
        allowed_root=artifact_path.parent,
    )
    model = HistoricalParkingModel.from_artifact(payload)
    lots = load_snapshots(snapshot_path)
    if not lots:
        raise ValueError("snapshot input contains no real lots")
    events = load_event_plan(event_plan_path) if event_plan_path else []
    rows = forecast_rows(model, lots, events=events)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=output.parent,
            prefix=f".{output.name}.",
            delete=False,
        ) as temporary:
            writer = csv.DictWriter(temporary, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = temporary.name
        os.chmod(temporary_path, 0o644)
        os.replace(temporary_path, output)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    return {
        "rows": len(rows),
        "lots": len(lots),
        "experimental_forecasts": sum(row["experimental_probability"] is not None for row in rows),
        "unsupported_forecasts": sum(row["experimental_probability"] is None for row in rows),
        "evaluated_forecasts": 0,
        "artifact_sha256": artifact_sha256,
        "report_sha256": digest,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--artifact-sha256", required=True)
    parser.add_argument("--snapshots", required=True, type=Path)
    parser.add_argument("--events", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            generate_report(
                args.artifact,
                args.artifact_sha256,
                args.snapshots,
                args.output,
                event_plan_path=args.events,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
