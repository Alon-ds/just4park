"""public-lots-service: the FastAPI application for public parking (port 8002).

This module builds the app: it registers the error handlers and middleware, includes the
routers (lots, gate, navigation, pricing, diagnostics) and starts or stops the optional
background tasks around the app's life:

    startup:   download and verify the forecast model from S3, warm up the historical data,
               start the GIS archive worker, start the demo-lot sync (each only if enabled).
    shutdown:  stop the archive worker and the demo-lot sync.

It does not search parking itself; the search is in `routes/lots.py`. A feature being coded
here does not mean it runs in every environment: it depends on the settings and flags.
"""

import asyncio
import logging
from contextlib import suppress

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from services.prediction_service.s3_model_cache import ensure_model_cached
from services.prediction_service.serving import _load_v1_artifact_cached
from services.public_lots_service.routes import diagnostics, gate, lots, navigation, pricing
from services.public_lots_service.services import historical_s3_reader
from services.public_lots_service.services.demo_lot import demo_lot_worker
from services.public_lots_service.services.gis_s3_archive import archive_worker
from services.shared.config import check_production_settings, settings
from services.shared.database import SessionLocal
from services.shared.errors import register_error_handlers
from services.shared.middleware import register_middleware, service_health

logger = logging.getLogger(__name__)

check_production_settings()

app = FastAPI(title="public-lots-service")
register_error_handlers(app)
register_middleware(app)
app.include_router(lots.router)
app.include_router(gate.router)
app.include_router(navigation.router)
app.include_router(pricing.router)
app.include_router(diagnostics.router)
_archive_stop: asyncio.Event | None = None
_archive_task: asyncio.Task[None] | None = None
_demo_lot_task: asyncio.Task[None] | None = None


@app.on_event("startup")
async def prepare_optional_v1_model() -> None:
    """At startup, when S3 model storage is enabled, download the V1 model from S3 into the local
    cache and check its checksum. Raises an error if the bucket or key is missing.
    """
    if not settings.S3_MODEL_STORAGE_ENABLED:
        return
    if not settings.S3_DATA_BUCKET or not settings.S3_MODEL_KEY:
        raise RuntimeError("S3 model storage is enabled but its bucket or key is missing")

    cache_path = await asyncio.to_thread(
        ensure_model_cached,
        bucket=settings.S3_DATA_BUCKET,
        key=settings.S3_MODEL_KEY,
        expected_sha256=settings.PREDICTION_V1_ARTIFACT_SHA256,
        cache_dir=settings.S3_MODEL_CACHE_DIR,
        region=settings.AWS_REGION,
        version_id=settings.S3_MODEL_VERSION_ID or None,
    )
    settings.PREDICTION_V1_ARTIFACT_PATH = str(cache_path)
    settings.PREDICTION_V1_ARTIFACT_ROOT = str(cache_path.parent)
    await asyncio.to_thread(
        _load_v1_artifact_cached,
        str(cache_path),
        str(cache_path.parent),
        settings.PREDICTION_V1_ARTIFACT_SHA256,
    )
    logger.info("V1 model loaded from checksum-verified local S3 cache")


_historical_warm_task: asyncio.Task[None] | None = None


@app.on_event("startup")
async def warm_historical_aggregate() -> None:
    """At startup, when enabled, begin loading the historical availability data from S3 in the
    background.
    """
    global _historical_warm_task
    if settings.HISTORICAL_S3_AGGREGATE_ENABLED:
        _historical_warm_task = asyncio.create_task(
            historical_s3_reader.warm_up(), name="historical-aggregate-warm-up"
        )


@app.on_event("startup")
async def start_optional_gis_archive_worker() -> None:
    """Start the background worker that archives GIS readings to S3, if archiving is enabled."""
    global _archive_stop, _archive_task
    if not settings.S3_ARCHIVE_ENABLED:
        return
    _archive_stop = asyncio.Event()
    _archive_task = asyncio.create_task(
        archive_worker(SessionLocal, stop_event=_archive_stop),
        name="gis-s3-archive-worker",
    )


@app.on_event("shutdown")
async def stop_optional_gis_archive_worker() -> None:
    """Stop the archive worker (signal it, cancel it and wait for it to end)."""
    if _archive_stop is not None:
        _archive_stop.set()
    if _archive_task is not None:
        _archive_task.cancel()
        with suppress(asyncio.CancelledError):
            await _archive_task


@app.on_event("startup")
async def start_optional_demo_lot() -> None:
    """Start the background task that keeps the demo lot's data updated, if the demo lot is
    enabled.
    """
    global _demo_lot_task
    if settings.DEMO_LOT_ENABLED:
        _demo_lot_task = asyncio.create_task(demo_lot_worker(SessionLocal), name="demo-lot-sync")


@app.on_event("shutdown")
async def stop_optional_demo_lot() -> None:
    """Stop the demo lot task and wait for it to end."""
    global _demo_lot_task
    if _demo_lot_task is not None:
        _demo_lot_task.cancel()
        with suppress(asyncio.CancelledError):
            await _demo_lot_task
        _demo_lot_task = None


@app.get("/health")
async def health() -> JSONResponse:
    """Health check of the service."""
    return await service_health("public-lots-service")
