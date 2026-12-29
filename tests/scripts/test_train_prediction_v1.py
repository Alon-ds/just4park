import csv
import hashlib
import json

import pytest

from scripts.ml.train_prediction_v1 import train_artifact


def test_training_requires_manifest_checksum_and_eligible_count(tmp_path):
    source = tmp_path / "eligible.csv"
    fields = [
        "canonical_lot_id",
        "observed_at",
        "fetched_at",
        "status",
        "binary_target",
        "training_eligible",
    ]
    with source.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerow(
            {
                "canonical_lot_id": "tlv_10",
                "observed_at": "2026-12-01T08:00:00+00:00",
                "fetched_at": "2026-12-01T08:01:00+00:00",
                "status": "AVAILABLE",
                "binary_target": "1",
                "training_eligible": "true",
            }
        )
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "dataset_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "dataset_version": "prediction-v3-consolidated-1",
                "row_counts": {"training_eligible_records": 1},
            }
        )
    )
    output = tmp_path / "model.json"

    result = train_artifact(source, manifest, output)

    assert result["training_rows"] == 1
    assert result["supported_lots"] == 1
    assert result["artifact_sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert output.stat().st_mode & 0o777 == 0o600


def test_training_refuses_source_checksum_mismatch(tmp_path):
    source = tmp_path / "eligible.csv"
    source.write_text(
        "canonical_lot_id,observed_at,fetched_at,status,binary_target,training_eligible\n"
        "tlv_10,2026-12-01T08:00:00+00:00,2026-12-01T08:01:00+00:00,AVAILABLE,1,true\n"
    )
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "dataset_sha256": "0" * 64,
                "dataset_version": "prediction-v3-consolidated-1",
                "row_counts": {"training_eligible_records": 1},
            }
        )
    )
    with pytest.raises(ValueError, match="checksum"):
        train_artifact(source, manifest, tmp_path / "model.json")
