"""Generate an evidence-preserving rolling 48-hour V1 research forecast grid."""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.generate_prediction_v1_forecast_report import (
    _label,
    _research_event_context,
    load_event_plan,
    load_snapshots,
)
from services.prediction_service.context import Event
from services.prediction_service.registry import load_trusted_json_artifact
from services.prediction_service.v1 import (
    JERUSALEM,
    HistoricalParkingModel,
    HistoryEstimate,
    Observation,
    TransitionEstimate,
    estimate_history,
    historical_weight,
    predict_v1,
    round_horizon_minutes,
)

ROLLING_HORIZONS = tuple(range(10, 2881, 10))
_TRANSITION_HORIZONS = tuple(range(10, 180, 10))


def _day(local: datetime) -> str:
    return local.date().isoformat()


def _transition_index(
    rows: tuple[Observation, ...],
    *,
    issue_at: datetime,
    model: HistoricalParkingModel,
) -> dict[tuple[str, str, int], TransitionEstimate]:
    """Index empirical transition pairs once for every lot/status/horizon."""
    config = model.config
    issue_utc = issue_at.astimezone(UTC)
    per_lot: dict[str, list[Observation]] = defaultdict(list)
    for row in rows:
        if (
            row.training_eligible
            and row.available is not None
            and row.status in {"AVAILABLE", "LIMITED", "FULL"}
            and row.fetched_at.tzinfo is not None
            and row.fetched_at <= issue_utc
        ):
            per_lot[row.lot_id].append(row)

    grouped: dict[tuple[int, str], list[tuple[str, datetime, bool]]] = defaultdict(list)
    for lot_id, observations in per_lot.items():
        observations.sort(key=lambda item: item.fetched_at)
        for left_index, current in enumerate(observations):
            for target in observations[left_index + 1 :]:
                delta = (target.fetched_at - current.fetched_at).total_seconds()
                if delta > _TRANSITION_HORIZONS[-1] * 60 + config.transition_tolerance_seconds:
                    break
                for horizon in _TRANSITION_HORIZONS:
                    if abs(delta - horizon * 60) <= config.transition_tolerance_seconds:
                        grouped[(horizon, current.status)].append(
                            (
                                lot_id,
                                current.fetched_at.astimezone(JERUSALEM),
                                target.available is True,
                            )
                        )

    result: dict[tuple[str, str, int], TransitionEstimate] = {}
    lots = set(per_lot)
    states = {item.status for values in per_lot.values() for item in values}
    alpha, beta = config.beta_prior_alpha, config.beta_prior_beta
    for lot_id in lots:
        for status in states:
            for horizon in _TRANSITION_HORIZONS:
                per_lot_pairs = [
                    (day, positive)
                    for pair_lot, day, positive in grouped[(horizon, status)]
                    if pair_lot == lot_id
                ]
                per_lot_days = {day.date() for day, _ in per_lot_pairs}
                global_pairs = [(day, positive) for _, day, positive in grouped[(horizon, status)]]
                global_days = {day.date() for day, _ in global_pairs}
                if (
                    len(per_lot_pairs) >= config.min_transition_samples
                    and len(per_lot_days) >= config.min_transition_days
                ):
                    pairs = per_lot_pairs
                    level = 1
                    limitations = ("per-lot empirical conditional transition; research-only",)
                elif (
                    len(global_pairs) >= config.global_transition_samples
                    and len(global_days) >= config.global_transition_days
                ):
                    pairs = global_pairs
                    level = 2
                    limitations = (
                        "broader empirical transition for same current status; research-only",
                    )
                else:
                    result[(lot_id, status, horizon)] = TransitionEstimate(
                        None,
                        len(per_lot_pairs),
                        len(per_lot_days),
                        3,
                        status,
                        horizon,
                        ("insufficient per-lot and broader transition evidence",),
                    )
                    continue
                positives = sum(positive for _, positive in pairs)
                result[(lot_id, status, horizon)] = TransitionEstimate(
                    (positives + alpha) / (len(pairs) + alpha + beta),
                    len(pairs),
                    len({day.date() for day, _ in pairs}),
                    level,
                    status,
                    horizon,
                    limitations,
                )
    return result


def rolling_forecast_rows(
    model: HistoricalParkingModel,
    lots: list[dict[str, Any]],
    *,
    events: list[Event] | None = None,
    horizons: tuple[int, ...] = ROLLING_HORIZONS,
) -> list[dict[str, object]]:
    """Predict all requested lots/horizons with cached history and transition cohorts."""
    events = events or []
    history_cache: dict[tuple[str, int, int], HistoryEstimate] = {}
    history_by_lot = {
        lot_id: tuple(row for row in model.observations if row.lot_id == lot_id)
        for lot_id in {str(lot["lot_id"]) for lot in lots}
    }
    transition_by_issue: dict[datetime, dict[tuple[str, str, int], TransitionEstimate]] = {}
    output: list[dict[str, object]] = []

    for lot in lots:
        issue_at = lot["issue_at"]
        if not isinstance(issue_at, datetime) or issue_at.tzinfo is None:
            raise ValueError("lot issue_at must be timezone-aware")
        issue_utc = issue_at.astimezone(__import__("datetime").UTC)
        if issue_utc not in transition_by_issue:
            transition_by_issue[issue_utc] = _transition_index(
                model.observations, issue_at=issue_utc, model=model
            )
        transition_index = transition_by_issue[issue_utc]
        lot_id = str(lot["lot_id"])
        lot_rows = history_by_lot[lot_id]
        for exact_horizon in horizons:
            if isinstance(exact_horizon, bool) or exact_horizon < 0 or exact_horizon > 2880:
                raise ValueError("rolling horizon must be between 0 and 2880 minutes")
            arrival_at = issue_utc + timedelta(minutes=exact_horizon)
            local_arrival = arrival_at.astimezone(JERUSALEM)
            bucket = local_arrival.hour * 6 + local_arrival.minute // 10
            history_key = (lot_id, local_arrival.weekday(), bucket)
            history = history_cache.get(history_key)
            if history is None:
                history = estimate_history(
                    lot_rows,
                    lot_id,
                    arrival_at,
                    issue_utc,
                    config=model.config,
                )
                history_cache[history_key] = history

            rounded = round_horizon_minutes(exact_horizon)
            current_status = lot.get("current_status")
            transition = (
                transition_index.get((lot_id, str(current_status).upper(), rounded))
                if rounded in _TRANSITION_HORIZONS and current_status is not None
                else None
            )
            context = _research_event_context(events, lot, arrival_at, issue_utc)
            prediction = predict_v1(
                historical=history,
                transition=transition,
                issue_at=issue_utc,
                arrival_at=arrival_at,
                current_status=current_status,
                current_source=lot.get("current_source"),
                current_observed_at=lot.get("current_observed_at"),
                current_fetched_at=lot.get("current_fetched_at"),
                config=model.config,
                lot_id=lot_id,
                context=context,
            )
            configured_current = 1.0 - historical_weight(rounded)
            output.append(
                {
                    "lot_id": lot_id,
                    "lot_name": lot["name"],
                    "issue_at": issue_utc.isoformat(),
                    "local_target_date": _day(local_arrival),
                    "current_occupancy": current_status,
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
                    "current_state_age_seconds": prediction.current_state_age_seconds,
                    "exact_horizon_minutes": prediction.exact_horizon_minutes,
                    "rounded_horizon_minutes": prediction.rounded_horizon_minutes,
                    "target_arrival_at": prediction.arrival_at.isoformat(),
                    "historical_probability": prediction.historical_probability,
                    "current_conditional_probability": prediction.current_conditional_probability,
                    "configured_current_occupancy_weight": configured_current,
                    "effective_current_occupancy_weight": prediction.current_occupancy_weight,
                    "effective_historical_weight": prediction.historical_weight,
                    "historical_contribution": (
                        prediction.historical_probability * prediction.historical_weight
                        if prediction.historical_probability is not None
                        and prediction.historical_weight is not None
                        else None
                    ),
                    "current_occupancy_contribution": (
                        prediction.current_conditional_probability
                        * prediction.current_occupancy_weight
                        if prediction.current_conditional_probability is not None
                        and prediction.current_occupancy_weight is not None
                        else None
                    ),
                    "experimental_probability": prediction.base_probability,
                    "production_probability": None,
                    "forecast_status": (
                        "issued" if prediction.base_probability is not None else "unsupported"
                    ),
                    "predicted_status": _label(prediction.base_probability),
                    "validated_for_production": False,
                    "model_version": prediction.model_version,
                    "historical_fallback_level": prediction.fallback_level,
                    "historical_sample_count": prediction.sample_count,
                    "distinct_observation_days": prediction.distinct_observation_days,
                    "evidence_volume": prediction.evidence_volume,
                    "reliability": prediction.reliability,
                    "transition_probability": prediction.current_conditional_probability,
                    "transition_evidence_count": (
                        transition.sample_count if transition is not None else 0
                    ),
                    "transition_fallback_level": (
                        transition.fallback_level if transition is not None else None
                    ),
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
    return output


def summarize_grid(rows: list[dict[str, Any]]) -> dict[str, object]:
    total = len(rows)
    supported = sum(row.get("experimental_probability") is not None for row in rows)
    by_lot: dict[str, Counter[str]] = defaultdict(Counter)
    by_date: dict[str, Counter[str]] = defaultdict(Counter)
    by_horizon: dict[str, Counter[str]] = defaultdict(Counter)
    by_fallback: dict[str, Counter[str]] = defaultdict(Counter)
    abstentions: Counter[str] = Counter()
    for row in rows:
        state = "supported" if row.get("experimental_probability") is not None else "unsupported"
        by_lot[str(row["lot_id"])][state] += 1
        by_horizon[str(row["rounded_horizon_minutes"])][state] += 1
        target = datetime.fromisoformat(str(row["target_arrival_at"]))
        by_date[target.astimezone(JERUSALEM).date().isoformat()][state] += 1
        by_fallback[str(row.get("historical_fallback_level", 5))][state] += 1
        if state == "unsupported":
            abstentions[str(row.get("unavailable_reason") or "unspecified")] += 1

    def to_plain(mapping: dict[str, Counter[str]]) -> dict[str, dict[str, int]]:
        return {
            key: {
                "supported": value["supported"],
                "unsupported": value["unsupported"],
                "total": value["supported"] + value["unsupported"],
            }
            for key, value in sorted(mapping.items())
        }

    return {
        "total_slots": total,
        "supported_slots": supported,
        "unsupported_slots": total - supported,
        "coverage_percentage": round(100 * supported / total, 4) if total else 0.0,
        "lots": len(by_lot),
        "horizons_minutes": len(by_horizon),
        "local_target_dates": len(by_date),
        "coverage_by_lot": to_plain(by_lot),
        "coverage_by_local_date": to_plain(by_date),
        "coverage_by_horizon": to_plain(by_horizon),
        "coverage_by_historical_fallback_level": to_plain(by_fallback),
        "abstention_reasons": dict(sorted(abstentions.items())),
        "evaluated_forecasts": 0,
    }


def _write_text_atomic(path: Path, content: str, *, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            delete=False,
        ) as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            temporary = stream.name
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            delete=False,
        ) as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
            temporary = stream.name
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def _svg_chart(
    lot: dict[str, Any], observations: list[Observation], rows: list[dict[str, Any]]
) -> str:
    width, height = 1000, 420
    left, right, top, bottom = 86, 30, 70, 76
    issue: datetime = lot["issue_at"]
    future = issue.timestamp() + 48 * 3600
    history = [row for row in observations if row.lot_id == str(lot["lot_id"])]
    start = min((row.fetched_at.timestamp() for row in history), default=issue.timestamp())
    start = min(start, issue.timestamp() - 24 * 3600)

    def x(at: datetime) -> float:
        return left + (at.timestamp() - start) / (future - start) * (width - left - right)

    def y(probability: float) -> float:
        return top + (1 - probability) * (height - top - bottom)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{left}" y="32" font-family="sans-serif" font-size="20">{html.escape(str(lot["name"]))} ({html.escape(str(lot["lot_id"]))})</text>',
    ]
    for tick in range(6):
        probability = tick / 5
        yy = y(probability)
        svg.append(
            f'<line x1="{left}" y1="{yy:.1f}" x2="{width - right}" y2="{yy:.1f}" stroke="#dddddd"/>'
        )
        svg.append(
            f'<text x="{left - 34}" y="{yy + 5:.1f}" font-family="sans-serif" font-size="12">{probability:.1f}</text>'
        )
    issue_x = x(issue)
    svg.append(
        f'<line x1="{issue_x:.1f}" y1="{top}" x2="{issue_x:.1f}" y2="{height - bottom}" stroke="#555" stroke-dasharray="6 5"/>'
    )
    svg.append(
        f'<text x="{issue_x + 5:.1f}" y="{top + 15}" font-family="sans-serif" font-size="12">issue</text>'
    )
    for item in history:
        if item.available is not None:
            svg.append(
                f'<circle cx="{x(item.fetched_at):.1f}" cy="{y(float(item.available)):.1f}" r="3" fill="#2563eb" opacity="0.65"/>'
            )
    forecast_values = [
        (datetime.fromisoformat(str(row["target_arrival_at"])), row["experimental_probability"])
        for row in rows
        if row["lot_id"] == lot["lot_id"] and row["experimental_probability"] is not None
    ]
    segments: list[list[tuple[datetime, float]]] = []
    for at, probability in forecast_values:
        if not segments or at - segments[-1][-1][0] > timedelta(minutes=10):
            segments.append([])
        segments[-1].append((at, float(probability)))
    for segment in segments:
        points = " ".join(f"{x(at):.1f},{y(probability):.1f}" for at, probability in segment)
        svg.append(f'<polyline points="{points}" fill="none" stroke="#059669" stroke-width="2"/>')
    svg.extend(
        [
            f'<circle cx="{left + 12}" cy="{height - 26}" r="4" fill="#2563eb"/>',
            f'<text x="{left + 23}" y="{height - 22}" font-family="sans-serif" font-size="13">Observed historical outcomes</text>',
            f'<line x1="{left + 230}" y1="{height - 26}" x2="{left + 250}" y2="{height - 26}" stroke="#059669" stroke-width="2"/>',
            f'<text x="{left + 258}" y="{height - 22}" font-family="sans-serif" font-size="13">Experimental V1 forecasts</text>',
            "</svg>",
        ]
    )
    return "\n".join(svg)


def generate_rolling_grid(
    artifact_path: str | Path,
    artifact_sha256: str,
    snapshot_path: str | Path,
    csv_path: str | Path,
    json_path: str | Path,
    *,
    event_plan_path: str | Path | None = None,
    charts_dir: str | Path | None = None,
    horizons: tuple[int, ...] = ROLLING_HORIZONS,
) -> dict[str, object]:
    artifact = Path(artifact_path)
    payload = load_trusted_json_artifact(
        artifact,
        expected_sha256=artifact_sha256,
        allowed_root=artifact.parent,
    )
    model = HistoricalParkingModel.from_artifact(payload)
    lots = load_snapshots(snapshot_path)
    if not lots:
        raise ValueError("snapshot input contains no current lots")
    if any(str(lot["lot_id"]) not in set(payload["supported_lots"]) for lot in lots):
        raise ValueError("snapshot lot is absent from the trained artifact scope")
    events = load_event_plan(event_plan_path) if event_plan_path else []
    rows = rolling_forecast_rows(model, lots, events=events, horizons=horizons)
    summary = summarize_grid(rows)
    summary.update(
        {
            "model_id": payload["model_id"],
            "model_version": payload["model_version"],
            "artifact_sha256": artifact_sha256,
            "dataset_sha256": payload["dataset_sha256"],
            "issue_at": lots[0]["issue_at"].astimezone(UTC).isoformat(),
            "validated_for_production": False,
            "resolution_minutes": 10,
            "forecast_window_minutes": 2880,
        }
    )
    _write_csv(Path(csv_path), rows)
    json_payload = json.dumps({"summary": summary, "forecasts": rows}, ensure_ascii=False, indent=2)
    _write_text_atomic(Path(json_path), json_payload + "\n")
    if charts_dir is not None:
        directory = Path(charts_dir)
        directory.mkdir(parents=True, exist_ok=True)
        eligible = [
            lot
            for lot in lots
            if any(
                row["lot_id"] == lot["lot_id"] and row["experimental_probability"] is not None
                for row in rows
            )
        ]
        for lot in eligible[:10]:
            safe_id = "".join(
                char if char.isalnum() or char in "-_." else "_" for char in str(lot["lot_id"])
            )
            _write_text_atomic(
                directory / f"{safe_id}.svg",
                _svg_chart(lot, list(model.observations), rows),
            )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--artifact-sha256", required=True)
    parser.add_argument("--snapshots", required=True, type=Path)
    parser.add_argument("--events", type=Path)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--json", required=True, type=Path)
    parser.add_argument("--charts-dir", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            generate_rolling_grid(
                args.artifact,
                args.artifact_sha256,
                args.snapshots,
                args.csv,
                args.json,
                event_plan_path=args.events,
                charts_dir=args.charts_dir,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
