"""Protected operational diagnostics for S3 archiving and model readiness."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.prediction_service.s3_model_cache import _sha256, model_cache_status
from services.public_lots_service.routes.lots import require_internal_key
from services.public_lots_service.services.gis_s3_archive import archive_format_status
from services.shared.aws_s3_session import s3_credentials_status
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.models import OccupancySnapshot
from services.shared.models.s3_archive import GISArchiveOutbox, GISArchiveWatermark

router = APIRouter(prefix="/internal/diagnostics", tags=["internal-diagnostics"])


@router.get("/s3", dependencies=[Depends(require_internal_key)])
async def s3_readiness(session: AsyncSession = Depends(get_session)) -> dict[str, object]:
    """Report whether S3 use is ready: whether AWS credentials are available (and from which
    provider), whether the configured model file matches its expected checksum, and the state of
    the GIS archive (last success, pending and failed uploads, and whether the local snapshot
    count matches the archived count). Credentials themselves are never returned.
    """
    credentials: dict[str, object]
    try:
        credentials = s3_credentials_status()
    except Exception as exc:
        credentials = {
            "available": False,
            "provider": None,
            "error": type(exc).__name__,
        }

    model_sha = settings.PREDICTION_V1_ARTIFACT_SHA256
    model_path = settings.PREDICTION_V1_ARTIFACT_PATH
    model_verified = False
    if model_path and model_sha:
        try:
            model_verified = _sha256(Path(model_path)) == model_sha
        except OSError:
            model_verified = False

    archive_enabled = settings.S3_ARCHIVE_ENABLED
    archive_state: dict[str, object] = {
        "enabled": archive_enabled,
        "collection_interval_seconds": archive_format_status()["collection_interval_seconds"],
        "last_success_at": None,
        "archived_batches": 0,
        "archived_observations": 0,
        "archived_snapshot_rows": 0,
        "pending_operations": None if not archive_enabled else 0,
        "failed_operations": None if not archive_enabled else 0,
        "local_archived_snapshot_rows": None,
        "reconciled": None,
    }
    if archive_enabled:
        watermark = await session.get(GISArchiveWatermark, 1)
        pending = await session.scalar(
            select(func.count())
            .select_from(GISArchiveOutbox)
            .where(GISArchiveOutbox.status == "pending")
        )
        failed = await session.scalar(
            select(func.count())
            .select_from(GISArchiveOutbox)
            .where(GISArchiveOutbox.status == "pending", GISArchiveOutbox.attempts > 0)
        )
        local_archived_snapshots = await session.scalar(
            select(func.count())
            .select_from(OccupancySnapshot)
            .where(
                OccupancySnapshot.collection_cycle_id.in_(
                    select(GISArchiveOutbox.collection_cycle_id).where(
                        GISArchiveOutbox.status == "archived"
                    )
                )
            )
        )
        archived_snapshot_count = watermark.archived_snapshot_count if watermark else 0
        archive_state.update(
            {
                "last_success_at": watermark.last_fetched_at.isoformat()
                if watermark and watermark.last_fetched_at
                else None,
                "archived_batches": watermark.archived_batch_count if watermark else 0,
                "archived_observations": watermark.archived_record_count if watermark else 0,
                "archived_snapshot_rows": archived_snapshot_count,
                "pending_operations": int(pending or 0),
                "failed_operations": int(failed or 0),
                "local_archived_snapshot_rows": int(local_archived_snapshots or 0),
                "reconciled": int(local_archived_snapshots or 0) == archived_snapshot_count,
            }
        )

    cache_status = model_cache_status()
    source = (
        str(cache_status["source"])
        if model_verified and cache_status
        else "local-cache"
        if model_verified
        else "unavailable"
    )
    s3_read_passed = credentials.get("available") and source == "s3" and model_verified
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "s3_credentials": credentials,
        "s3_read_status": "passed" if s3_read_passed else "unverified",
        "s3_write_status": "passed"
        if archive_enabled and archive_state["archived_batches"]
        else "unverified",
        "archive": archive_state,
        "model": {
            "storage_source": source,
            "loaded_version": settings.PREDICTION_MODEL_VERSION or None,
            "sha256": model_sha or None,
            "checksum_verified": model_verified,
        },
        "database_backup": {
            "last_verified_at": None,
            "restore_validation": "not_verified",
        },
        "production_prediction_gate": settings.PREDICTION_RELEASE_GATE_PASSED,
    }
