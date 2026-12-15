#!/usr/bin/env python3
"""Summarize point-in-time state persistence across requested horizons."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd

from services.prediction_service.tournament import build_examples, normalize

DEFAULT_HORIZONS = (10, 20, 30, 60, 120, 180, 360, 720, 1440, 2880)


def summarize(
    path: Path, horizons: tuple[int, ...] = DEFAULT_HORIZONS, *, minimum_ci_days: int = 8
) -> list[dict[str, object]]:
    raw = pd.read_csv(path)
    if "fetched_at" not in raw.columns:
        raise ValueError("fetched_at is required; the analysis will not infer retrieval time")
    if "source_type" in raw.columns:
        raw = raw[raw["source_type"] == "real_gis"]
    observations = normalize(raw)
    if observations.empty:
        raise ValueError("no leakage-safe, timestamped observations")

    by_horizon = {
        horizon: build_examples(observations, horizon, issue_stride_minutes=10)
        for horizon in horizons
    }
    key_sets = [
        set(zip(frame["lot_id"], frame["as_of"], strict=False))
        for frame in by_horizon.values()
        if not frame.empty
    ]
    common_keys = set.intersection(*key_sets) if len(key_sets) == len(horizons) else set()
    use_common = bool(common_keys)
    report: list[dict[str, object]] = []
    for horizon in horizons:
        examples = by_horizon[horizon]
        if examples.empty:
            report.append(
                {
                    "horizon_minutes": horizon,
                    "common_cohort": use_common,
                    "common_cohort_examples": len(common_keys) if use_common else 0,
                    "examples": 0,
                    "lots": 0,
                    "confidence_intervals": None,
                }
            )
            continue
        if use_common:
            row_keys = list(zip(examples["lot_id"], examples["as_of"], strict=False))
            examples = examples[[key in common_keys for key in row_keys]].copy()
        target = examples["target"].to_numpy(dtype=float)
        persistence = examples["cur_available"].to_numpy(dtype=float)
        predicted_available = persistence >= 0.5
        predicted_full = ~predicted_available
        actual_available = target == 1
        actual_full = ~actual_available
        tp = int((predicted_available & actual_available).sum())
        tn = int((predicted_full & actual_full).sum())
        fp = int((predicted_available & actual_full).sum())
        fn = int((predicted_full & actual_available).sum())
        local_day = examples["as_of"].dt.tz_convert("Asia/Jerusalem").dt.date.astype(str)
        per_day = {}
        brier_rows = (persistence - target) ** 2
        for day in sorted(local_day.unique()):
            mask = local_day == day
            per_day[day] = {
                "n": int(mask.sum()),
                "accuracy": float((persistence[mask] == target[mask]).mean()),
                "brier": float(brier_rows[mask].mean()),
            }
        brier_ci = accuracy_ci = None
        if local_day.nunique() >= minimum_ci_days:
            rng = np.random.default_rng(20261209 + horizon)
            days = np.asarray(sorted(local_day.unique()))
            brier_samples, accuracy_samples = [], []
            for _ in range(2000):
                sampled = rng.choice(days, size=len(days), replace=True)
                indexes = np.concatenate(
                    [np.flatnonzero(local_day.to_numpy() == day) for day in sampled]
                )
                brier_samples.append(float(brier_rows[indexes].mean()))
                accuracy_samples.append(float((persistence[indexes] == target[indexes]).mean()))
            brier_ci = [float(x) for x in np.quantile(brier_samples, [0.025, 0.975])]
            accuracy_ci = [float(x) for x in np.quantile(accuracy_samples, [0.025, 0.975])]
        eligible_lots = {}
        for lot, rows in examples.groupby("lot_id"):
            lot_days = rows["as_of"].dt.tz_convert("Asia/Jerusalem").dt.date.nunique()
            if len(rows) >= 30 and lot_days >= 3:
                eligible_lots[str(lot)] = {
                    "n": int(len(rows)),
                    "local_days": int(lot_days),
                    "availability_rate": float(rows["target"].mean()),
                    "persistence_accuracy": float(
                        (rows["cur_available"].to_numpy() == rows["target"].to_numpy()).mean()
                    ),
                    "persistence_brier": float(
                        ((rows["cur_available"] - rows["target"]) ** 2).mean()
                    ),
                }
        report.append(
            {
                "horizon_minutes": horizon,
                "common_cohort": use_common,
                "common_cohort_examples": len(common_keys) if use_common else 0,
                "examples": len(examples),
                "lots": int(examples["lot_id"].nunique()),
                "local_issue_days": int(local_day.nunique()),
                "target_available_count": int(actual_available.sum()),
                "target_full_count": int(actual_full.sum()),
                "target_availability_rate": float(target.mean()),
                "persistence_accuracy": float((persistence == target).mean()),
                "persistence_brier": float(((persistence - target) ** 2).mean()),
                "p_available_given_available_now": (
                    float(target[persistence == 1].mean()) if (persistence == 1).any() else None
                ),
                "p_available_given_full_now": (
                    float(target[persistence == 0].mean()) if (persistence == 0).any() else None
                ),
                "p_full_given_available_now": (
                    float(1 - target[persistence == 1].mean()) if (persistence == 1).any() else None
                ),
                "p_full_given_full_now": (
                    float(1 - target[persistence == 0].mean()) if (persistence == 0).any() else None
                ),
                "false_availability_rate": fp / max(1, tp + fp),
                "false_unavailability_rate": fn / max(1, tn + fn),
                "balanced_accuracy": 0.5 * (tp / max(1, tp + fn) + tn / max(1, tn + fp)),
                "confidence_intervals": {
                    "method": "day-block bootstrap, 2000 resamples; unavailable below minimum independent days",
                    "minimum_independent_days": minimum_ci_days,
                    "persistence_brier_95": brier_ci,
                    "persistence_accuracy_95": accuracy_ci,
                },
                "per_local_day": per_day,
                "per_lot_when_n_ge_30_and_days_ge_3": eligible_lots,
            }
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", required=True, type=Path, help="Analysis CSV with real provenance and fetched_at"
    )
    parser.add_argument("--output", required=True, type=Path, help="Output summary CSV")
    args = parser.parse_args()
    report = summarize(args.input)
    args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(report[0]))
        writer.writeheader()
        writer.writerows(
            {
                key: json.dumps(value, sort_keys=True) if isinstance(value, dict | list) else value
                for key, value in row.items()
            }
            for row in report
        )
    args.output.chmod(0o600)
    print(f"wrote {len(report)} horizon summaries to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
