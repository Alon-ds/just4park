"""Durable experimental model registry with checksum-verified JSON artifacts only."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

ALLOWED_STATES = {"experimental", "validated_candidate", "approved", "retired", "invalid"}


@dataclass(frozen=True)
class RegisteredModel:
    model_id: str
    model_version: str
    model_family: str
    artifact_path: str
    artifact_sha256: str
    dataset_sha256: str
    feature_schema_version: str
    feature_schema_sha256: str
    trained_at: str
    supported_horizons: list[int]
    supported_lots: list[str]
    source_provenance_class: str
    limitations: list[str]
    payload: dict[str, Any]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_trusted_json_artifact(
    artifact_path: str | Path, *, expected_sha256: str, allowed_root: str | Path
) -> dict[str, Any]:
    """Read a JSON model artifact after path and digest verification; never unpickle."""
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


async def register_experimental_model(session: AsyncSession, model: RegisteredModel) -> bool:
    """Insert one immutable experimental version; return False when it already exists."""
    result = await session.execute(
        text("""
INSERT INTO prediction.model_registry (
  model_id, model_version, model_family, artifact_path, artifact_sha256,
  dataset_sha256, feature_schema_version, feature_schema_sha256, trained_at,
  supported_horizons, supported_lots, source_provenance_class, lifecycle_state, limitations
) VALUES (
  :model_id, :model_version, :model_family, :artifact_path, :artifact_sha256,
  :dataset_sha256, :feature_schema_version, :feature_schema_sha256, :trained_at,
  :supported_horizons, :supported_lots, :source_provenance_class, 'experimental', :limitations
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
            "trained_at": model.trained_at,
            "supported_horizons": model.supported_horizons,
            "supported_lots": model.supported_lots,
            "source_provenance_class": model.source_provenance_class,
            "limitations": json.dumps(model.limitations),
        },
    )
    return result.scalar_one_or_none() is not None
