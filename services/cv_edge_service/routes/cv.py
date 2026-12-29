"""Host-only demo API: upload a gate video, run it against a lot, watch the count live."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from pydantic import BaseModel, Field

from services.cv_edge_service.gate import GateLine, Point
from services.cv_edge_service.lots_client import LotsServiceError
from services.cv_edge_service.runs import Run, RunManager, RunOptions
from services.cv_edge_service.storage import StoredVideo, VideoStore
from services.cv_edge_service.video import VideoError, first_frame_jpeg
from services.shared.auth import require_role
from services.shared.errors import FORBIDDEN, NOT_FOUND, VALIDATION, AppError
from services.shared.models import User

router = APIRouter(prefix="/v1/cv", tags=["cv"])
require_host = require_role("host")


def get_store(request: Request) -> VideoStore:
    """The video store of the application."""
    store: VideoStore = request.app.state.video_store
    return store


def get_runs(request: Request) -> RunManager:
    """The run manager of the application."""
    runs: RunManager = request.app.state.runs
    return runs


class VideoOut(BaseModel):
    """A video in a response, marking whether it is the bundled sample."""

    id: str
    filename: str
    size_bytes: int
    duration_s: float
    is_sample: bool


def _video_out(v: StoredVideo) -> VideoOut:
    """Convert a stored video to the response."""
    return VideoOut(
        id=v.id,
        filename=v.filename,
        size_bytes=v.size_bytes,
        duration_s=v.duration_s,
        is_sample=v.owner_id is None,
    )


class LineIn(BaseModel):
    """A gate line from the app: two points (0 to 1) and whether to invert the direction."""

    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)
    x2: float = Field(ge=0, le=1)
    y2: float = Field(ge=0, le=1)
    invert: bool = False


class RunIn(BaseModel):
    """Request to start a run: the video, the lot, the line, the minimum confidence, the frame
    stride and the real-time flag.
    """

    video_id: str = Field(min_length=1, max_length=64)
    lot_id: str = Field(min_length=1, max_length=128)
    line: LineIn
    min_confidence: float = Field(default=0.4, ge=0.05, le=0.95)
    frame_stride: int = Field(default=1, ge=1, le=10)
    realtime: bool = True


class RunOut(BaseModel):
    """A run in a response: its status, progress, counts, latest lot count, recent events and
    error.
    """

    id: str
    lot_id: str
    video_id: str
    status: str
    frames_done: int
    frames_total: int
    video_time_s: float
    entered: int
    exited: int
    occupancy: dict[str, Any] | None
    events: list[dict[str, Any]]
    error: str | None


def _run_out(run: Run) -> RunOut:
    """Convert a run to the response."""
    return RunOut(
        id=run.id,
        lot_id=run.lot_id,
        video_id=run.video_id,
        status=run.status,
        frames_done=run.frames_done,
        frames_total=run.frames_total,
        video_time_s=run.video_time_s,
        entered=run.entered,
        exited=run.exited,
        occupancy=run.occupancy,
        events=list(run.events),
        error=run.error,
    )


@router.get("/videos", response_model=list[VideoOut])
async def list_videos(
    host: User = Depends(require_host), store: VideoStore = Depends(get_store)
) -> list[VideoOut]:
    """List the host's videos (and the sample)."""
    return [_video_out(v) for v in store.list(str(host.id))]


@router.post("/videos", response_model=VideoOut, status_code=201)
async def upload_video(
    file: UploadFile,
    host: User = Depends(require_host),
    store: VideoStore = Depends(get_store),
) -> VideoOut:
    """Upload a video for the host (creates it, 201)."""
    return _video_out(await store.save(file, str(host.id)))


@router.get("/videos/{video_id}/preview", response_class=Response)
async def video_preview(
    video_id: str, host: User = Depends(require_host), store: VideoStore = Depends(get_store)
) -> Response:
    """First frame as JPEG, to draw the gate line on."""
    _, path = store.get(video_id, str(host.id))
    try:
        jpeg = await asyncio.to_thread(first_frame_jpeg, path)
    except VideoError as exc:
        raise AppError(VALIDATION, "File is not a readable video", 422) from exc
    return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=60"})


@router.post("/runs", response_model=RunOut, status_code=202)
async def start_run(
    body: RunIn,
    request: Request,
    host: User = Depends(require_host),
    store: VideoStore = Depends(get_store),
    runs: RunManager = Depends(get_runs),
) -> RunOut:
    """Start a counting run on a video for a lot. Checks that the host may operate the lot, then
    starts the run (202).
    """
    _, path = store.get(body.video_id, str(host.id))
    try:
        line = GateLine(
            Point(body.line.x1, body.line.y1),
            Point(body.line.x2, body.line.y2),
            invert=body.line.invert,
        )
    except ValueError as exc:
        raise AppError(VALIDATION, "Gate line needs two different points", 422) from exc
    # Host role is not enough: verify the user's permission for this exact lot.
    # Reject before starting the background video task.
    try:
        await runs.lots.authorize_operator(body.lot_id, request.headers["authorization"])
    except LotsServiceError as exc:
        if exc.code == "FORBIDDEN":
            raise AppError(FORBIDDEN, "Not authorized for this parking lot", 403) from exc
        if exc.code == "NOT_FOUND":
            raise AppError(NOT_FOUND, "Parking lot not found", 404) from exc
        raise AppError("LOTS_SERVICE_UNAVAILABLE", "Cannot verify gate access", 503) from exc

    run = runs.start(
        owner_id=str(host.id),
        lot_id=body.lot_id,
        video_id=body.video_id,
        path=path,
        options=RunOptions(
            line=line,
            min_confidence=body.min_confidence,
            frame_stride=body.frame_stride,
            realtime=body.realtime,
        ),
    )
    return _run_out(run)


def _own_run(run_id: str, host: User, runs: RunManager) -> Run:
    """The run with the id if it belongs to the host; otherwise a 404 error."""
    run = runs.get(run_id, str(host.id))
    if run is None:
        raise AppError(NOT_FOUND, "Run not found", 404)
    return run


@router.get("/runs/{run_id}", response_model=RunOut)
async def get_run(
    run_id: str, host: User = Depends(require_host), runs: RunManager = Depends(get_runs)
) -> RunOut:
    """The status of a run."""
    return _run_out(_own_run(run_id, host, runs))


@router.get("/runs/{run_id}/frame", response_class=Response)
async def run_frame(
    run_id: str, host: User = Depends(require_host), runs: RunManager = Depends(get_runs)
) -> Response:
    """Latest processed frame with the gate line and vehicle boxes; 204 before the first."""
    run = _own_run(run_id, host, runs)
    if run.preview_jpeg is None:
        return Response(status_code=204)
    return Response(
        run.preview_jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"}
    )


@router.post("/runs/{run_id}/stop", response_model=RunOut)
async def stop_run(
    run_id: str, host: User = Depends(require_host), runs: RunManager = Depends(get_runs)
) -> RunOut:
    """Stop a run and return its state."""
    run = _own_run(run_id, host, runs)
    runs.stop(run)
    return _run_out(run)
