from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from services.cv_edge_service.detector import Detector, YoloDetector
from services.cv_edge_service.lots_client import LotsClient
from services.cv_edge_service.routes import cv, spots
from services.cv_edge_service.runs import DetectorFactory, RunManager
from services.cv_edge_service.spots import build_monitors
from services.cv_edge_service.storage import VideoStore
from services.shared.config import check_production_settings, settings
from services.shared.errors import register_error_handlers

check_production_settings()


def yolo_detector() -> Detector:
    """Create the YOLO detector with the model and confidence from the settings."""
    return YoloDetector(settings.CV_MODEL, confidence=settings.YOLO_CONFIDENCE)


def configure(
    app: FastAPI,
    *,
    lots: LotsClient | None = None,
    detector_factory: DetectorFactory | None = None,
) -> None:
    """Wire the video store and run manager (tests pass a fake lots transport / detector)."""
    app.state.video_store = VideoStore(
        Path(settings.CV_VIDEO_DIR),
        max_bytes=settings.CV_MAX_UPLOAD_MB * 1024 * 1024,
        sample=Path(settings.CV_SAMPLE_VIDEO),
    )
    app.state.runs = RunManager(
        lots or LotsClient(settings.PUBLIC_LOTS_SERVICE_URL, settings.INTERNAL_API_KEY),
        detector_factory or yolo_detector,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Service startup and shutdown: create the run manager and the spot monitors if needed, start
    every monitor, and on shutdown stop them and the running counts.
    """
    if not hasattr(app.state, "runs"):
        configure(app)
    if not hasattr(app.state, "spot_monitors"):
        app.state.spot_monitors = build_monitors(
            Path(settings.CV_SPOTS_DIR), interval_s=settings.CV_SPOTS_INTERVAL_S
        )
    for monitor in app.state.spot_monitors.values():
        monitor.start()
    yield
    for monitor in app.state.spot_monitors.values():
        await monitor.stop()
    runs: RunManager = app.state.runs
    await runs.shutdown()
    await runs.lots.aclose()


app = FastAPI(title="cv-edge-service", lifespan=lifespan)
register_error_handlers(app)
app.include_router(cv.router)
app.include_router(spots.router)


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check of the CV service."""
    return {"status": "ok", "service": "cv-edge-service"}
