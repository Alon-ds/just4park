"""Fit research-only short-horizon models and emit a protected 48-hour artifact.

Inputs are explicit CSV exports. Outputs are created with exclusive file creation
and owner-only permissions; this script never connects to a database or serving API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from services.prediction_service import tournament as t

RESEARCH_HORIZONS = (10, 30, 60)
SLOTS = 48 * 6


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_private(path: Path, content: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    fd = path.open("xb")
    try:
        fd.write(content)
    finally:
        fd.close()
    path.chmod(0o600)


def _current_features(
    history: pd.DataFrame, current: pd.DataFrame, issue_time: pd.Timestamp, horizon: int
) -> pd.DataFrame:
    issue_rows = current[
        (current["record_type"] == "latest")
        & (current["fetched_at"] <= issue_time)
        & (
            (issue_time - current["fetched_at"])
            .dt.total_seconds()
            .between(0, t.MAX_STATE_AGE_SECONDS)
        )
        & current["status"].isin(t.LABELS)
    ].copy()
    if issue_rows.empty:
        return pd.DataFrame(columns=["lot_id", *t.FEATURES])
    history_known = history[
        (history["fetched_at"] <= issue_time)
        & (history["fetched_at"] > issue_time - pd.to_timedelta(60, unit="min"))
    ]
    recent_rates = (
        history_known.assign(_available=history_known["status"].map(t.LABELS))
        .groupby("lot_id")["_available"]
        .mean()
    )
    target = issue_time + pd.to_timedelta(horizon, unit="min")
    local = target.tz_convert(t.TIMEZONE)
    hour = local.hour + local.minute / 60
    issue_rows["target_hour"] = local.hour
    issue_rows["target_weekday"] = local.weekday()
    issue_rows["target_hour_sin"] = np.sin(2 * np.pi * hour / 24)
    issue_rows["target_hour_cos"] = np.cos(2 * np.pi * hour / 24)
    issue_rows["target_is_friday"] = float(local.weekday() == 4)
    issue_rows["target_is_saturday"] = float(local.weekday() == 5)
    issue_rows["cur_available"] = issue_rows["status"].map(t.LABELS).astype(int)
    issue_rows["cur_limited"] = (issue_rows["status"] == "LIMITED").astype(int)
    issue_rows["age_seconds"] = (issue_time - issue_rows["fetched_at"]).dt.total_seconds()
    issue_rows["status_duration_seconds"] = (
        issue_time - issue_rows["observed_at"]
    ).dt.total_seconds()
    issue_rows["recent_available_share"] = (
        issue_rows["lot_id"].map(recent_rates).fillna(issue_rows["cur_available"])
    )
    issue_rows = issue_rows[issue_rows["status_duration_seconds"] >= 0]
    return issue_rows[["lot_id", "target_hour", *t.FEATURES]].reset_index(drop=True)


# Keep this string separate so pandas accepts its fixed-width duration parser.
RECENT_WINDOW = "60min"


def generate(history_path: Path, current_path: Path, out_dir: Path) -> dict[str, object]:
    history = pd.read_csv(history_path)
    current = pd.read_csv(current_path)
    for frame in (history, current):
        for column in ("observed_at", "fetched_at"):
            frame[column] = pd.to_datetime(frame[column], utc=True, format="ISO8601")
    issue_time = pd.to_datetime(current["issued_at"], utc=True).max()
    history = history[
        history["source_type"].eq(t.REAL_SOURCE_TYPE) & history["status"].isin(t.LABELS)
    ].copy()
    obs = t.normalize(history)
    dataset_digest = t.dataset_sha256(obs)
    candidates: dict[int, tuple[str, object, tuple[float, float], dict[str, object]]] = {}
    for horizon in RESEARCH_HORIZONS:
        examples = t.build_examples(obs, horizon, issue_stride_minutes=10)
        parts = t.split_by_time(examples)
        if any(part.empty for part in parts.values()) or parts["holdout"]["target"].nunique() < 2:
            continue
        models = t._fit_candidates(parts["train"])
        validation = parts["validation"]
        scores = {
            name: t._brier(validation["target"].to_numpy(), model.predict(validation))
            for name, model in models.items()
        }
        best = min(t.CANDIDATES, key=lambda name: (scores[name], t.CANDIDATES.index(name)))
        calibrator = t._fit_sigmoid(
            models[best].predict(parts["calibration"]), parts["calibration"]["target"].to_numpy()
        )
        candidates[horizon] = (
            best,
            models[best],
            calibrator,
            {
                "examples": len(examples),
                "train": len(parts["train"]),
                "validation": len(parts["validation"]),
                "calibration": len(parts["calibration"]),
                "holdout": len(parts["holdout"]),
                "validation_brier": scores[best],
                "best_baseline": min(t.BASELINES, key=lambda name: scores[name]),
                "validation_scores": scores,
            },
        )

    forecasts: list[dict[str, object]] = []
    live_status: dict[str, dict[str, object]] = {}
    latest = current[current["record_type"] == "latest"]
    for row in latest.to_dict("records"):
        age = (issue_time - row["fetched_at"]).total_seconds()
        if row["status"] in t.LABELS and 0 <= age <= t.MAX_STATE_AGE_SECONDS:
            live_status[str(row["lot_id"])] = row
    for slot in range(1, SLOTS + 1):
        lead = slot * 10
        horizon = lead if lead in candidates else None
        for lot_id, current_row in sorted(live_status.items()):
            probability = None
            model_name = None
            state = "unsupported"
            if horizon is not None:
                features = _current_features(history, current, issue_time, horizon)
                features = features[features["lot_id"] == lot_id]
                if not features.empty:
                    model_name, model, calibrator, _ = candidates[horizon]
                    probability = float(t._apply_sigmoid(model.predict(features), calibrator)[0])
                    state = "experimental_model_estimate"
            arrival = issue_time + pd.to_timedelta(lead, unit="min")
            forecasts.append(
                {
                    "lot_id": lot_id,
                    "issued_at": issue_time.isoformat(),
                    "arrival_at": arrival.isoformat(),
                    "lead_minutes": lead,
                    "availability_probability": probability,
                    "estimate_state": state,
                    "model_horizon_minutes": horizon,
                    "model_name": model_name,
                    "current_status": current_row["status"],
                    "occupancy_fetched_at": current_row["fetched_at"].isoformat(),
                    "occupancy_age_seconds": (
                        issue_time - current_row["fetched_at"]
                    ).total_seconds(),
                    "validated_forecast": False,
                    "serving_mode": "research_only",
                }
            )

    model_files = {}
    for horizon, (name, model, calibrator, metrics) in candidates.items():
        model_id = f"prediction-v3-exp-{horizon}m-{dataset_digest[:12]}"
        path = out_dir / f"{model_id}.pkl"
        blob = pickle.dumps({"model": model, "calibrator": calibrator}, protocol=5)
        _atomic_private(path, blob)
        model_files[str(horizon)] = {
            "model_id": model_id,
            "model_name": name,
            "path": str(path),
            "sha256": sha256(path),
            "validation_metrics": metrics,
        }
    csv_path = out_dir / "experimental_forecast_48h_checkpoint04.csv"
    _atomic_private(csv_path, pd.DataFrame(forecasts).to_csv(index=False).encode())
    report = {
        "lifecycle": "experimental",
        "serving_mode": "research_only",
        "issue_time": issue_time.isoformat(),
        "issue_time_source": "current occupancy artifact issued_at",
        "training_cutoff": obs["fetched_at"].max().isoformat(),
        "dataset_sha256": dataset_digest,
        "feature_schema_sha256": t.feature_schema_sha256(),
        "provenance": "manifest_declared_real_gis; not independently verified",
        "weather_influence": 0,
        "supported_model_horizons_minutes": sorted(candidates),
        "candidate_models": model_files,
        "current_binary_fresh_lots": len(live_status),
        "forecast_rows": len(forecasts),
        "experimental_estimate_rows": sum(
            r["availability_probability"] is not None for r in forecasts
        ),
        "unsupported_rows": sum(r["estimate_state"] == "unsupported" for r in forecasts),
        "validated_forecast_rows": 0,
        "limitations": [
            "Short-horizon research estimates only; all longer lead slots are unsupported and null.",
            "Historical provider lineage is manifest-declared, not independently verified.",
            "Model selection uses validation; holdout is not used for selection or fit.",
            "No events, closures, traffic, or weather features are included.",
            "Output is not connected to serving, ranking, or shadow persistence.",
        ],
        "forecast_csv": {"path": str(csv_path), "sha256": sha256(csv_path)},
    }
    report_path = out_dir / "experimental_forecast_48h_checkpoint04.json"
    _atomic_private(report_path, (json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
    report["report_path"] = str(report_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = generate(args.history, args.current, args.output_dir)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
