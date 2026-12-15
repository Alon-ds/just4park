"""Build immutable V1.1 research artifacts from approved S3 inputs in memory.

This script reads historical inputs through AWS CLI stdout and never writes source
datasets locally. It writes only content-addressed artifacts under forecasts/shadow.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import subprocess
from datetime import datetime
from pathlib import Path

from services.prediction_service.v1 import (
    HistoricalParkingModel,
    Observation,
    observation_from_row,
)

BUCKET = "just4park-data-prod"
MANIFEST_KEY = (
    "training/sha256/0d3810449621b95880c4eb3925de592da9cac9bb9be18bcd1707c414414269d7/"
    "prediction_v3_consolidated_manifest.json"
)
DATA_KEY = (
    "training/sha256/bb56853abffb3603dc38b699887982eb58235e54d6d9bdbc45085d1e8ba3373c/"
    "prediction_v3_consolidated_analysis.csv"
)
V10_GRID_KEY = (
    "forecasts/shadow/sha256/34caf6a1f1967347ea39c6413cb459e42298ba1e37595dec1cfc7ee0f314f6c6/"
    "prediction-v1-checkpoint12b-48h-grid-2026-12-11.csv"
)
ISSUE_AT = datetime.fromisoformat("2026-12-11T16:07:53.348180+00:00")


def s3_read(key: str) -> bytes:
    return subprocess.run(
        ["aws", "s3", "cp", f"s3://{BUCKET}/{key}", "-", "--no-progress"],
        check=True,
        capture_output=True,
    ).stdout


def s3_write(key: str, body: bytes, content_type: str) -> None:
    head = subprocess.run(
        ["aws", "s3api", "head-object", "--bucket", BUCKET, "--key", key],
        capture_output=True,
    )
    if head.returncode == 0:
        existing = s3_read(key)
        if hashlib.sha256(existing).digest() != hashlib.sha256(body).digest():
            raise ValueError(f"content-addressed S3 object collision at {key}")
        return
    if b"Not Found" not in head.stderr and b"404" not in head.stderr:
        raise RuntimeError("cannot verify content-addressed S3 key before write")
    subprocess.run(
        [
            "aws",
            "s3",
            "cp",
            "-",
            f"s3://{BUCKET}/{key}",
            "--no-progress",
            "--content-type",
            content_type,
        ],
        input=body,
        check=True,
        capture_output=True,
    )


def content_key(body: bytes, name: str) -> str:
    digest = hashlib.sha256(body).hexdigest()
    return f"forecasts/shadow/sha256/{digest}/{name}"


def main() -> None:
    manifest_bytes = s3_read(MANIFEST_KEY)
    manifest = json.loads(manifest_bytes)
    source_bytes = s3_read(DATA_KEY)
    source_sha = hashlib.sha256(source_bytes).hexdigest()
    if source_sha != manifest.get("dataset_sha256"):
        raise ValueError("approved manifest dataset digest does not match the CSV content")

    observations: list[Observation] = []
    eligible_rows = 0
    for row in csv.DictReader(io.StringIO(source_bytes.decode("utf-8"))):
        if row.get("training_eligible", "").lower() == "true":
            eligible_rows += 1
        observation = observation_from_row(row)
        if observation is not None:
            observations.append(observation)
    if len({row.lot_id for row in observations}) != 54:
        raise ValueError("approved source did not produce the expected 54-lot model universe")

    artifact = HistoricalParkingModel.create_artifact(observations, source_sha)
    implementation_path = Path(__file__).resolve().parents[1] / "services/prediction_service/v1.py"
    implementation_sha = hashlib.sha256(implementation_path.read_bytes()).hexdigest()
    artifact["research_metadata"] = {
        "source_manifest_s3_uri": f"s3://{BUCKET}/{MANIFEST_KEY}",
        "source_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "source_dataset_s3_uri": f"s3://{BUCKET}/{DATA_KEY}",
        "source_dataset_version": manifest.get("dataset_version"),
        "source_revision": manifest.get("source_revision"),
        "inference_implementation_sha256": implementation_sha,
        "eligible_rows_before_v1_1_deduplication": eligible_rows,
        "eligible_observations_after_v1_1_deduplication": len(artifact["observations"]),
        "temporal_dependence_method": "weekday/ten-minute-cell lag-1 AR(1) design effect; constant and sparse series abstain",
        "positive_horizon_policy": "exact zero reports current metadata only; positive horizons below 10 minutes abstain",
        "training_cutoff": artifact["training_cutoff"],
        "issue_at": ISSUE_AT.isoformat(),
        "production_enabled": False,
        "release_gate_changed": False,
        "limits": [
            "source manifest has no revision and reports zero independently verified provenance",
            "training observations cover Monday through Thursday only; no weekend training labels",
            "48-hour outputs are forecasts, not evaluated outcomes",
        ],
    }
    artifact_bytes = json.dumps(artifact, sort_keys=True, separators=(",", ":")).encode()
    artifact_key = content_key(artifact_bytes, "prediction-v1.1-research-model.json")
    s3_write(artifact_key, artifact_bytes, "application/json")

    v10_bytes = s3_read(V10_GRID_KEY)
    v10_rows = list(csv.DictReader(io.StringIO(v10_bytes.decode("utf-8"))))
    lot_ids = {row["lot_id"] for row in v10_rows}
    if len(v10_rows) != 15552 or len(lot_ids) != 54:
        raise ValueError("V1.0 grid does not match the expected 54 lots × 288 horizons")
    if any(
        datetime.fromisoformat(row["issue_at"].replace("Z", "+00:00")) != ISSUE_AT
        for row in v10_rows
    ):
        raise ValueError("V1.0 grid issue timestamp differs from the approved comparison issue")

    model = HistoricalParkingModel.from_artifact(artifact)
    fieldnames = [
        "lot_id",
        "lot_name",
        "issue_at",
        "target_arrival_at",
        "exact_horizon_minutes",
        "v1_0_probability",
        "v1_0_unavailable_reason",
        "v1_1_probability",
        "v1_1_unavailable_reason",
        "v1_1_sample_count",
        "v1_1_effective_sample_size",
        "v1_1_dependence_status",
        "current_occupancy",
        "current_source",
        "current_observed_at",
        "current_fetched_at",
        "is_future_prediction",
    ]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    v1_supported = 0
    v11_supported = 0
    future_rows = 0
    for row in v10_rows:
        target = datetime.fromisoformat(row["target_arrival_at"].replace("Z", "+00:00"))
        exact_horizon = float(row["exact_horizon_minutes"])
        current_status = row["current_occupancy"] or None
        current_source = row["current_source"] or None
        observed_at = (
            datetime.fromisoformat(row["provider_status_changed_at"])
            if row["provider_status_changed_at"]
            else None
        )
        fetched_at = (
            datetime.fromisoformat(row["current_fetched_at"]) if row["current_fetched_at"] else None
        )
        stale = (
            row["current_state_age_seconds"] in {"", None}
            or float(row["current_state_age_seconds"] or 0) < 0
            or float(row["current_state_age_seconds"] or 0) > 600
        )
        prediction = model.predict(
            lot_id=row["lot_id"],
            issue_at=ISSUE_AT,
            arrival_at=target,
            current_status=current_status,
            current_source=current_source,
            current_observed_at=observed_at,
            current_fetched_at=fetched_at,
            current_is_stale=stale,
        )
        is_future = exact_horizon > 0
        if is_future:
            future_rows += 1
            v1_supported += bool(row["experimental_probability"])
            v11_supported += prediction.base_probability is not None
        writer.writerow(
            {
                "lot_id": row["lot_id"],
                "lot_name": row["lot_name"],
                "issue_at": ISSUE_AT.isoformat(),
                "target_arrival_at": target.isoformat(),
                "exact_horizon_minutes": exact_horizon,
                "v1_0_probability": row["experimental_probability"] if is_future else "",
                "v1_0_unavailable_reason": row["unavailable_reason"]
                if is_future
                else "current-only slot excluded",
                "v1_1_probability": prediction.base_probability if is_future else "",
                "v1_1_unavailable_reason": prediction.unavailable_reason
                if is_future
                else "current-only slot excluded",
                "v1_1_sample_count": prediction.sample_count,
                "v1_1_effective_sample_size": prediction.effective_sample_size,
                "v1_1_dependence_status": prediction.dependence_status,
                "current_occupancy": current_status,
                "current_source": current_source,
                "current_observed_at": row["provider_status_changed_at"],
                "current_fetched_at": row["current_fetched_at"],
                "is_future_prediction": str(is_future).lower(),
            }
        )
    grid_bytes = output.getvalue().encode("utf-8")
    grid_key = content_key(grid_bytes, "prediction-v1.0-vs-v1.1-48h-grid-2026-12-11.csv")
    s3_write(grid_key, grid_bytes, "text/csv")

    comparison = {
        "comparison": "V1.0 versus V1.1, matched issue/cutoff/universe/horizons",
        "issue_at": ISSUE_AT.isoformat(),
        "training_cutoff": artifact["training_cutoff"],
        "lot_count": len(lot_ids),
        "grid_rows_including_current_only": len(v10_rows),
        "future_rows_scored_for_coverage": future_rows,
        "v1_0_future_supported_rows": v1_supported,
        "v1_1_future_supported_rows": v11_supported,
        "v1_0_future_coverage": v1_supported / future_rows,
        "v1_1_future_coverage": v11_supported / future_rows,
        "matched_heldout_outcomes": 0,
        "proper_scores": None,
        "accuracy_claim": None,
        "prior_walk_forward_baselines": {
            "holdout_date": "2026-12-03",
            "persistence_brier": 0.01852,
            "historical_frequency_brier": 0.04712,
            "transition_brier": 0.01714,
            "existing_v1_brier": 0.02633,
            "limitations": "single chronological holdout date; serially dependent rows; exploratory only; not a V1.1 comparison",
        },
        "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
        "grid_sha256": hashlib.sha256(grid_bytes).hexdigest(),
        "artifact_s3_uri": f"s3://{BUCKET}/{artifact_key}",
        "grid_s3_uri": f"s3://{BUCKET}/{grid_key}",
        "production_enabled": False,
    }
    comparison_bytes = json.dumps(comparison, sort_keys=True, indent=2).encode()
    comparison_key = content_key(
        comparison_bytes, "prediction-v1.1-comparison-manifest-2026-12-11.json"
    )
    s3_write(comparison_key, comparison_bytes, "application/json")
    print(
        json.dumps(
            {
                "artifact_uri": f"s3://{BUCKET}/{artifact_key}",
                "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
                "grid_uri": f"s3://{BUCKET}/{grid_key}",
                "grid_sha256": hashlib.sha256(grid_bytes).hexdigest(),
                "comparison_uri": f"s3://{BUCKET}/{comparison_key}",
                "comparison": comparison,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
