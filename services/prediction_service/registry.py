"""Durable experimental model registry with checksum-verified JSON artifacts only."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from services.prediction_service.v1 import (
    FEATURE_SCHEMA_VERSION,
    MODEL_ID,
    MODEL_VERSION,
    HistoricalParkingModel,
)

ALLOWED_STATES = {"experimental", "validated_candidate", "approved", "retired", "invalid"}


@dataclass(frozen=True)
class RegisteredModel:
    """A model entry in the registry: identity and version, artifact path and checksum, the dataset
    and feature-schema checksums it was trained with, training dates, supported lots and
    horizons, limitations and validation metrics.
    """

    model_id: str
    model_version: str
    model_family: str
    artifact_path: str
    artifact_sha256: str
    dataset_sha256: str
    feature_schema_version: str
    feature_schema_sha256: str
    configuration_sha256: str
    training_cutoff: datetime | None
    trained_at: datetime
    supported_horizons: list[int]
    supported_lots: list[str]
    source_provenance_class: str
    limitations: list[str]
    validation_metrics: dict[str, Any] = field(default_factory=dict)
    calibration_metadata: dict[str, Any] = field(default_factory=dict)


def sha256_file(path: Path) -> str:
    """Return the SHA-256 checksum of a file, read in 1 MB pieces so large files do not fill the
    memory.
    """
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def registered_v1_metadata(
    artifact: dict[str, Any],
    *,
    artifact_path: str,
    artifact_sha256: str,
    registered_at: datetime | None = None,
) -> RegisteredModel:
    """Build the registry record (RegisteredModel) from the V1 model file contents.

    It first checks that the file has the right format, a timezone-aware training cutoff, all
    required fields, and a configuration that matches its stored checksum. The record also says the
    model is "not_calibrated". Raises ValueError if anything is wrong.
    """
    if artifact.get("format") != "just4park-json-model-v1":
        raise ValueError("unsupported V1 model artifact")
    cutoff_raw = artifact.get("training_cutoff")
    if not isinstance(cutoff_raw, str):
        raise ValueError("V1 artifact is missing its training cutoff")
    cutoff = datetime.fromisoformat(cutoff_raw.replace("Z", "+00:00"))
    if cutoff.tzinfo is None:
        raise ValueError("V1 training cutoff must be timezone-aware")
    required = (
        "model_id",
        "model_version",
        "model_type",
        "dataset_sha256",
        "feature_schema_version",
        "feature_schema_sha256",
        "config_sha256",
        "supported_horizons",
        "supported_lots",
        "source_provenance_class",
        "limitations",
    )
    if any(key not in artifact for key in required):
        raise ValueError("V1 artifact metadata is incomplete")
    config = artifact.get("config")
    if not isinstance(config, dict):
        raise ValueError("V1 artifact configuration is missing")
    actual_config_sha = hashlib.sha256(
        json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if actual_config_sha != artifact["config_sha256"]:
        raise ValueError("V1 configuration checksum mismatch")
    created = registered_at or datetime.now(cutoff.tzinfo)
    return RegisteredModel(
        model_id=str(artifact["model_id"]),
        model_version=str(artifact["model_version"]),
        model_family=str(artifact["model_type"]),
        artifact_path=artifact_path,
        artifact_sha256=artifact_sha256,
        dataset_sha256=str(artifact["dataset_sha256"]),
        feature_schema_version=str(artifact["feature_schema_version"]),
        feature_schema_sha256=str(artifact["feature_schema_sha256"]),
        configuration_sha256=str(artifact["config_sha256"]),
        training_cutoff=cutoff,
        trained_at=created,
        supported_horizons=[int(value) for value in artifact["supported_horizons"]],
        supported_lots=[str(value) for value in artifact["supported_lots"]],
        source_provenance_class=str(artifact["source_provenance_class"]),
        limitations=[str(value) for value in artifact["limitations"]],
        calibration_metadata={
            "status": "not_calibrated",
            "weight_configuration": config,
            "occupancy_weight_anchors": [
                [10, 0.45],
                [20, 0.375],
                [30, 0.30],
                [60, 0.15],
                [90, 0.10],
                [120, 0.05],
                [180, 0.0],
            ],
        },
    )


def load_trusted_json_artifact(
    artifact_path: str | Path, *, expected_sha256: str, allowed_root: str | Path
) -> dict[str, Any]:
    """Read a model JSON file, but only after checking it is safe.

    The file must be a .json file inside the allowed folder, and its checksum must match the
    expected one. Raises ValueError otherwise. Nothing is unpickled, so loading cannot run code.
    """
    root = Path(allowed_root).resolve(strict=True)
    path = Path(artifact_path).resolve(strict=True)
    if not path.is_relative_to(root) or path.suffix.lower() != ".json" or not path.is_file():
        raise ValueError("Model artifact must be a JSON file inside the trusted artifact directory")
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise ValueError("Model artifact checksum mismatch")
    with path.open(encoding="utf-8") as stream:
        payload = json.load(stream)
    if not isinstance(payload, dict) or payload.get("format") != "just4park-json-model-v1":
        raise ValueError("Unsupported model artifact format")
    return payload


def load_registered_artifact(
    model: RegisteredModel, *, allowed_root: str | Path
) -> HistoricalParkingModel:
    """Load the V1 model for a registry record, after checking that the file matches the record.

    It checks the path, the checksum, the model id, version and dataset, the feature schema and the
    configuration. Raises ValueError if the file does not match what was registered.
    """
    root = Path(allowed_root).resolve(strict=True)
    artifact_path = Path(model.artifact_path)
    if artifact_path.is_absolute():
        raise ValueError("registry artifact paths must be relative to the trusted root")
    payload = load_trusted_json_artifact(
        root / artifact_path,
        expected_sha256=model.artifact_sha256,
        allowed_root=root,
    )
    if (
        payload.get("model_id") != model.model_id
        or payload.get("model_version") != model.model_version
        or payload.get("dataset_sha256") != model.dataset_sha256
        or payload.get("feature_schema_version") != model.feature_schema_version
        or payload.get("feature_schema_sha256") != model.feature_schema_sha256
        or payload.get("config_sha256") != model.configuration_sha256
    ):
        raise ValueError("artifact does not match its immutable registry metadata")
    if model.model_id != MODEL_ID or model.model_version != MODEL_VERSION:
        raise ValueError("unsupported experimental model version")
    if model.feature_schema_version != FEATURE_SCHEMA_VERSION:
        raise ValueError("incompatible feature schema")
    return HistoricalParkingModel.from_artifact(payload)


async def register_experimental_model(
    session: AsyncSession,
    model: RegisteredModel,
    *,
    allowed_root: str | Path,
) -> bool:
    """Save a new experimental model version in the registry table.

    It first loads the model file to make sure it is valid and that its lots match the record. A
    version can be saved only once. Returns True if a row was inserted, and False if the identical
    version was already there.
    """
    loaded = load_registered_artifact(model, allowed_root=allowed_root)
    if {row.lot_id for row in loaded.observations} != set(model.supported_lots):
        raise ValueError("registered supported-lot scope does not match artifact observations")
    result = await session.execute(
        text("""
INSERT INTO prediction.model_registry (
  model_id, model_version, model_family, artifact_path, artifact_sha256,
  dataset_sha256, feature_schema_version, feature_schema_sha256, configuration_sha256,
  training_cutoff, trained_at, supported_horizons, supported_lots, validation_metrics,
  calibration_metadata, source_provenance_class, lifecycle_state, limitations
) VALUES (
  :model_id, :model_version, :model_family, :artifact_path, :artifact_sha256,
  :dataset_sha256, :feature_schema_version, :feature_schema_sha256, :configuration_sha256,
  :training_cutoff, :trained_at, :supported_horizons, :supported_lots, :validation_metrics,
  :calibration_metadata, :source_provenance_class, 'experimental', :limitations
)
ON CONFLICT (model_id, model_version) DO NOTHING
RETURNING model_id
        """),
        {
            "model_id": model.model_id,
            "model_version": model.model_version,
            "model_family": model.model_family,
            "artifact_path": model.artifact_path,
            "artifact_sha256": model.artifact_sha256,
            "dataset_sha256": model.dataset_sha256,
            "feature_schema_version": model.feature_schema_version,
            "feature_schema_sha256": model.feature_schema_sha256,
            "configuration_sha256": model.configuration_sha256,
            "training_cutoff": model.training_cutoff,
            "trained_at": model.trained_at,
            "supported_horizons": model.supported_horizons,
            "supported_lots": model.supported_lots,
            "validation_metrics": json.dumps(model.validation_metrics, sort_keys=True),
            "calibration_metadata": json.dumps(model.calibration_metadata, sort_keys=True),
            "source_provenance_class": model.source_provenance_class,
            "limitations": json.dumps(model.limitations),
        },
    )
    if result.scalar_one_or_none() is not None:
        return True
    existing = await session.execute(
        text("""
SELECT artifact_sha256, dataset_sha256, feature_schema_sha256, configuration_sha256
FROM prediction.model_registry
WHERE model_id=:model_id AND model_version=:model_version
        """),
        {"model_id": model.model_id, "model_version": model.model_version},
    )
    row = existing.one_or_none()
    if row is None:
        raise RuntimeError("model registration conflict could not be verified")
    if tuple(row) != (
        model.artifact_sha256,
        model.dataset_sha256,
        model.feature_schema_sha256,
        model.configuration_sha256,
    ):
        raise ValueError("model version is already registered with different immutable metadata")
    return False


async def load_registered_experimental_model(
    session: AsyncSession,
    *,
    allowed_root: str | Path,
    model_id: str = MODEL_ID,
    model_version: str | None = None,
) -> HistoricalParkingModel:
    """Load the newest experimental model from the registry (or a specific version).

    It checks the database record and the model file (path, checksum, version) before returning the
    model.
    """
    if model_version is None:
        query = text("""
SELECT model_id, model_version, model_family, artifact_path, artifact_sha256,
       dataset_sha256, feature_schema_version, feature_schema_sha256,
       configuration_sha256, training_cutoff, trained_at, supported_horizons,
       supported_lots, source_provenance_class, limitations
FROM prediction.model_registry
WHERE model_id=:model_id AND lifecycle_state='experimental'
ORDER BY trained_at DESC, model_version DESC
LIMIT 1
        """)
        parameters = {"model_id": model_id}
    else:
        query = text("""
SELECT model_id, model_version, model_family, artifact_path, artifact_sha256,
       dataset_sha256, feature_schema_version, feature_schema_sha256,
       configuration_sha256, training_cutoff, trained_at, supported_horizons,
       supported_lots, source_provenance_class, limitations
FROM prediction.model_registry
WHERE model_id=:model_id AND model_version=:model_version
  AND lifecycle_state='experimental'
LIMIT 1
        """)
        parameters = {"model_id": model_id, "model_version": model_version}
    result = await session.execute(query, parameters)
    row = result.mappings().one_or_none()
    if row is None:
        raise ValueError("no matching experimental model is registered")
    model = RegisteredModel(
        model_id=row["model_id"],
        model_version=row["model_version"],
        model_family=row["model_family"],
        artifact_path=row["artifact_path"],
        artifact_sha256=row["artifact_sha256"].strip(),
        dataset_sha256=row["dataset_sha256"].strip(),
        feature_schema_version=row["feature_schema_version"],
        feature_schema_sha256=row["feature_schema_sha256"].strip(),
        configuration_sha256=row["configuration_sha256"].strip(),
        training_cutoff=row["training_cutoff"],
        trained_at=row["trained_at"],
        supported_horizons=list(row["supported_horizons"]),
        supported_lots=list(row["supported_lots"]),
        source_provenance_class=row["source_provenance_class"],
        limitations=list(row["limitations"]),
    )
    return load_registered_artifact(model, allowed_root=allowed_root)
