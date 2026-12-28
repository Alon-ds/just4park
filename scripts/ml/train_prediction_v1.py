"""Build a checksum-verified JSON artifact from manifest-eligible V1 observations."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from services.prediction_service.v1 import HistoricalParkingModel, load_training_observations


def train_artifact(
    source_csv: str | Path, manifest_path: str | Path, output_path: str | Path
) -> dict[str, Any]:
    """Build the V1 model artifact from the training CSV. The CSV's checksum and its number of
    eligible rows must match the protected manifest. The artifact is written as JSON (no pickle)
    and its summary is returned.
    """
    source = Path(source_csv)
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    observations, dataset_sha256 = load_training_observations(source)
    if manifest.get("dataset_sha256") != dataset_sha256:
        raise ValueError("source CSV does not match the protected manifest checksum")
    expected_count = manifest.get("row_counts", {}).get("training_eligible_records")
    if not isinstance(expected_count, int) or len(observations) != expected_count:
        raise ValueError("eligible training row count does not match the protected manifest")
    if manifest.get("dataset_version") != "prediction-v3-consolidated-1":
        raise ValueError("unsupported consolidated training dataset version")

    artifact = HistoricalParkingModel.create_artifact(observations, dataset_sha256)
    payload = json.dumps(artifact, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output.parent,
            prefix=f".{output.name}.",
            delete=False,
        ) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = temporary.name
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, output)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)
    return {
        "model_id": artifact["model_id"],
        "model_version": artifact["model_version"],
        "training_rows": artifact["eligible_observation_count"],
        "supported_lots": len(artifact["supported_lots"]),
        "dataset_sha256": dataset_sha256,
        "artifact_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "format": artifact["format"],
    }


def main() -> None:
    """Command-line entry: takes the CSV, the manifest and the output path, and prints the artifact
    summary.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(train_artifact(args.csv, args.manifest, args.output), sort_keys=True))


if __name__ == "__main__":
    main()
