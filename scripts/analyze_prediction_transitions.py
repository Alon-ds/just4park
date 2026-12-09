#!/usr/bin/env python3
"""Summarize point-in-time state persistence across requested horizons."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import pandas as pd

from services.prediction_service.tournament import build_examples, normalize

DEFAULT_HORIZONS = (10, 20, 30, 60, 120, 180, 360, 720, 1440, 2880)


def summarize(path: Path, horizons: tuple[int, ...] = DEFAULT_HORIZONS) -> list[dict[str, int | float]]:
    raw = pd.read_csv(path)
    if "fetched_at" not in raw.columns:
        raise ValueError("fetched_at is required; the analysis will not infer retrieval time")
    observations = normalize(raw)
    if observations.empty:
        raise ValueError("no leakage-safe, timestamped observations")

    report: list[dict[str, int | float]] = []
    for horizon in horizons:
        examples = build_examples(observations, horizon, issue_stride_minutes=10)
        if examples.empty:
            report.append(
                {"horizon_minutes": horizon, "examples": 0, "lots": 0}
            )
            continue
        target = examples["target"].to_numpy(dtype=float)
        persistence = examples["cur_available"].to_numpy(dtype=float)
        predicted_available = persistence == 1
        report.append(
            {
                "horizon_minutes": horizon,
                "examples": len(examples),
                "lots": int(examples["lot_id"].nunique()),
                "target_availability_rate": float(target.mean()),
                "persistence_accuracy": float((persistence == target).mean()),
                "persistence_brier": float(((persistence - target) ** 2).mean()),
                "false_availability_rate": float(
                    ((predicted_available) & (target == 0)).sum()
                    / max(1, predicted_available.sum())
                ),
            }
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Analysis CSV with real provenance and fetched_at")
    parser.add_argument("--output", required=True, type=Path, help="Output summary CSV")
    args = parser.parse_args()
    report = summarize(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(report[0]))
        writer.writeheader()
        writer.writerows(report)
    print(f"wrote {len(report)} horizon summaries to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
