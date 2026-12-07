"""Model registry for prediction artifacts.

Tracks model lifecycle from experimental through production.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class ModelStatus(StrEnum):
    experimental = "experimental"
    trained = "trained"
    shadow = "shadow"
    eligible = "eligible_for_review"
    approved = "approved"
    production = "production"
    rejected = "rejected"
    retired = "retired"


@dataclass
class ModelRecord:
    model_id: str
    model_version: str
    status: ModelStatus
    training_date: datetime
    training_cutoff: datetime
    dataset_version: str
    feature_schema_version: str
    supported_lots: list[str]
    supported_horizons: list[int]
    evaluation_results: dict = field(default_factory=dict)
    calibration_metadata: dict = field(default_factory=dict)
    training_config: dict = field(default_factory=dict)
    artifact_checksum: str = ""
    validation_status: str = "pending"
    created_at: datetime | None = None


def compute_checksum(data: dict) -> str:
    raw = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


class ModelRegistry:
    def __init__(self, storage_dir: Path | None = None):
        self._records: dict[str, ModelRecord] = {}
        self._storage_dir = storage_dir

    def register(self, record: ModelRecord) -> str:
        if record.status == ModelStatus.production:
            raise ValueError("Cannot register directly as production — must pass review")
        record.created_at = record.created_at or record.training_date
        record.artifact_checksum = compute_checksum(asdict(record))
        self._records[record.model_id] = record
        return record.model_id

    def get(self, model_id: str) -> ModelRecord | None:
        return self._records.get(model_id)

    def promote(self, model_id: str, to_status: ModelStatus) -> bool:
        record = self._records.get(model_id)
        if record is None:
            return False
        allowed = {
            ModelStatus.experimental: {ModelStatus.trained},
            ModelStatus.trained: {ModelStatus.shadow, ModelStatus.rejected},
            ModelStatus.shadow: {ModelStatus.eligible, ModelStatus.rejected},
            ModelStatus.eligible: {ModelStatus.approved, ModelStatus.rejected},
            ModelStatus.approved: {ModelStatus.production, ModelStatus.rejected},
            ModelStatus.production: {ModelStatus.retired},
        }
        if to_status not in allowed.get(record.status, set()):
            return False
        if to_status == ModelStatus.production:
            if not self._validate_production_evidence(record):
                return False
        record.status = to_status
        return True

    @staticmethod
    def _validate_production_evidence(record: ModelRecord) -> bool:
        ev = record.evaluation_results
        cal = record.calibration_metadata
        if not ev or not cal:
            return False
        if ev.get("training_days_covered", 0) < 28:
            return False
        if ev.get("weekday_types_covered", 0) < 7:
            return False
        if ev.get("hourly_coverage_fraction", 0) < 0.70:
            return False
        if not ev.get("chronological_holdout"):
            return False
        if not cal.get("calibration_verified"):
            return False
        if not ev.get("independent_review"):
            return False
        if not record.supported_lots:
            return False
        if not record.supported_horizons:
            return False
        if not record.artifact_checksum:
            return False
        return True

    def list_by_status(self, status: ModelStatus) -> list[ModelRecord]:
        return [r for r in self._records.values() if r.status == status]

    def production_model(self) -> ModelRecord | None:
        models = self.list_by_status(ModelStatus.production)
        return models[0] if models else None
