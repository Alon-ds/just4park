"""Demo runs: process one video for one lot in the background and report progress.

State lives in memory, so the service runs as a single process (one uvicorn worker).
"""

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from services.cv_edge_service.detector import Detector
from services.cv_edge_service.gate import CrossingEvent, GateCounter, GateLine
from services.cv_edge_service.lots_client import LotsClient, LotsServiceError
from services.cv_edge_service.video import annotate, open_video
from services.shared.errors import AppError

log = logging.getLogger(__name__)

RunStatus = Literal["running", "done", "stopped", "failed"]
DetectorFactory = Callable[[], Detector]

MAX_ACTIVE_RUNS = 2  # inference is CPU-bound
KEEP_EVENTS = 50
KEEP_RUNS = 50
PREVIEW_EVERY_S = 0.3  # annotated preview frame refresh (wall clock)


@dataclass
class Run:
    """One counting run over a video for a lot: its owner, status, progress, the entered and exited
    counts, the lot's count after the last event, the recent events, and the latest preview
    frame.
    """

    id: str
    owner_id: str
    lot_id: str
    video_id: str
    realtime: bool
    status: RunStatus = "running"
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    frames_done: int = 0
    frames_total: int = 0
    video_time_s: float = 0.0
    entered: int = 0
    exited: int = 0
    occupancy: dict[str, Any] | None = None  # the lots-service count after the last event
    events: list[dict[str, Any]] = field(default_factory=list)  # newest first
    error: str | None = None
    preview_jpeg: bytes | None = field(default=None, repr=False)
    stop_requested: bool = field(default=False, repr=False)


@dataclass(frozen=True)
class RunOptions:
    """The settings of a run: the gate line, the minimum confidence, the frame stride and whether
    to play in real time.
    """

    line: GateLine
    min_confidence: float = 0.4
    frame_stride: int = 1
    realtime: bool = True


async def process_video(
    path: Path,
    detector: Detector,
    counter: GateCounter,
    run: Run,
    on_event: Callable[[CrossingEvent], Any],
    *,
    frame_stride: int = 1,
    realtime: bool = False,
    preview: bool = True,
) -> None:
    """Decode ``path``, track vehicles, and await ``on_event`` for every gate crossing.

    ``realtime`` paces processing to the video's own speed, as a live camera would deliver it.
    Blocking OpenCV / YOLO calls run in a worker thread.
    """
    with open_video(path) as (cap, info):
        run.frames_total = info.frame_count
        wall_start = time.monotonic()
        last_preview = -PREVIEW_EVERY_S
        index = -1
        while not run.stop_requested:
            ok, frame = await asyncio.to_thread(cap.read)
            if not ok:
                break
            index += 1
            run.frames_done = index + 1
            if index % frame_stride:
                continue
            t = index / info.fps
            run.video_time_s = round(t, 2)
            detections = await asyncio.to_thread(detector.track, frame)
            for event in counter.update(index, t, detections):
                await on_event(event)
            now = time.monotonic()
            if preview and now - last_preview >= PREVIEW_EVERY_S:
                run.preview_jpeg = await asyncio.to_thread(
                    annotate, frame, counter.line, detections
                )
                last_preview = now
            if realtime:
                ahead = t - (time.monotonic() - wall_start)
                if ahead > 0:
                    await asyncio.sleep(ahead)


class RunManager:
    """Starts and tracks counting runs (a few at a time, because detection uses a lot of CPU), and
    reports each crossing to the lots service.
    """

    def __init__(self, lots: LotsClient, detector_factory: DetectorFactory) -> None:
        """Create the manager with the lots client and a factory that creates a detector."""
        self.lots = lots
        self.detector_factory = detector_factory
        self._runs: dict[str, Run] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def active(self) -> int:
        """The number of runs that are still running."""
        return sum(1 for r in self._runs.values() if r.status == "running")

    def start(
        self, *, owner_id: str, lot_id: str, video_id: str, path: Path, options: RunOptions
    ) -> Run:
        """Start a run in the background. Refuses with 429 when too many runs are active."""
        if self.active() >= MAX_ACTIVE_RUNS:
            raise AppError("BUSY", "Too many demo runs in progress, try again shortly", 429)
        run = Run(
            id=uuid.uuid4().hex,
            owner_id=owner_id,
            lot_id=lot_id,
            video_id=video_id,
            realtime=options.realtime,
        )
        self._runs[run.id] = run
        self._forget_old()
        self._tasks[run.id] = asyncio.create_task(self._execute(run, path, options))
        return run

    def get(self, run_id: str, owner_id: str) -> Run | None:
        """The run with the id, only if it belongs to the owner; otherwise None."""
        run = self._runs.get(run_id)
        return run if run is not None and run.owner_id == owner_id else None

    def stop(self, run: Run) -> None:
        """Ask a run to stop; it ends at its next frame."""
        run.stop_requested = True

    async def wait(self, run_id: str) -> None:
        """Wait until the run's task finishes (used in tests)."""
        task = self._tasks.get(run_id)
        if task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def shutdown(self) -> None:
        """Ask all runs to stop and wait for them."""
        for run in self._runs.values():
            run.stop_requested = True
        await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    def _forget_old(self) -> None:
        """Drop the oldest finished runs, keeping a limited number."""
        done = [r for r in self._runs.values() if r.status != "running"]
        for run in done[: max(0, len(self._runs) - KEEP_RUNS)]:
            self._runs.pop(run.id, None)
            self._tasks.pop(run.id, None)

    async def _execute(self, run: Run, path: Path, options: RunOptions) -> None:
        """The body of a run: create a counter, process the video, and set the final status: done,
        stopped, or failed (a lots-service error or any processing error).
        """
        counter = GateCounter(options.line, min_confidence=options.min_confidence)

        async def on_event(event: CrossingEvent) -> None:
            """Send one crossing to the lots service, update the run's counts and its recent events
            list.
            """
            state = await self.lots.post_event(run.lot_id, event, operator_id=run.owner_id)
            run.occupancy = state
            if event.type == "entered":
                run.entered += 1
            else:
                run.exited += 1
            run.events.insert(
                0,
                {
                    "type": event.type,
                    "track_id": event.track_id,
                    "confidence": event.confidence,
                    "video_time_s": event.video_time_s,
                    "free_spots": state.get("free_spots"),
                    "at": datetime.now(UTC).isoformat(),
                },
            )
            del run.events[KEEP_EVENTS:]

        try:
            detector = await asyncio.to_thread(self.detector_factory)
            await process_video(
                path,
                detector,
                counter,
                run,
                on_event,
                frame_stride=options.frame_stride,
                realtime=options.realtime,
            )
            run.status = "stopped" if run.stop_requested else "done"
        except LotsServiceError as exc:
            run.status, run.error = "failed", exc.code or "LOTS_SERVICE_ERROR"
            log.warning("run %s: lots-service rejected an event: %s", run.id, exc)
        except Exception as exc:  # report, never crash the service
            run.status, run.error = "failed", "PROCESSING_ERROR"
            log.exception("run %s failed: %s", run.id, exc)
