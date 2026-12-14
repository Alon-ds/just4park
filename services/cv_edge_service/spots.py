"""Per-spot parking occupancy: classify every marked space as empty or occupied.

A lot is a directory under ``CV_SPOTS_DIR`` holding ``video.mp4`` (a camera that
sees the whole lot, or a recording of one) and ``mask.png`` (white rectangles,
one per parking space, same resolution as the video). One shared ``model.p``
(a scikit-learn classifier trained on 15x15 RGB crops, label 0 = empty) sits at
the top of ``CV_SPOTS_DIR``.

Unlike gate counting, this reads occupancy directly from each frame, so it
needs no trusted starting count and does not drift.

``SpotMonitor`` replays the video in a loop as a stand-in for a live camera and
re-classifies once per ``interval_s``; the API serves its latest snapshot.
"""

import asyncio
import logging
import pickle
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

CROP = 15
MODEL_FILE = "model.p"
VIDEO_FILE = "video.mp4"
MASK_FILE = "mask.png"
HISTORY = 120
JPEG_QUALITY = 75


@dataclass(frozen=True)
class Spot:
    x: int
    y: int
    w: int
    h: int


def spots_from_mask(mask: Any) -> list[Spot]:
    """One spot per connected white region of a single-channel mask, ordered top-left first."""
    import cv2

    _, binary = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)
    n, _, stats, _ = cv2.connectedComponentsWithStats(binary, 4, cv2.CV_32S)
    spots = [
        Spot(int(stats[i, 0]), int(stats[i, 1]), int(stats[i, 2]), int(stats[i, 3]))
        for i in range(1, n)
        if stats[i, 2] >= 3 and stats[i, 3] >= 3
    ]
    return sorted(spots, key=lambda s: (s.y, s.x))


def load_model(path: Path) -> Any:
    # The pickle is a project-owned artifact (never user-uploaded): unpickling runs code.
    with path.open("rb") as fh:
        return pickle.load(fh)  # noqa: S301


class SpotClassifier:
    """Wraps the 15x15-crop classifier. ``predict`` takes a matrix of flattened crops."""

    def __init__(self, model: Any) -> None:
        self.model = model

    def occupied(self, frame: Any, spots: list[Spot]) -> list[bool]:
        import cv2
        import numpy as np

        if not spots:
            return []
        h, w = frame.shape[:2]
        rows = []
        for s in spots:
            crop = frame[max(0, s.y) : min(h, s.y + s.h), max(0, s.x) : min(w, s.x + s.w)]
            if crop.size == 0:
                crop = np.zeros((CROP, CROP, 3), dtype=np.uint8)
            # INTER_AREA on [0,1] floats matches the skimage resize used in training
            # on >99% of crops (checked on the bundled sample video).
            small = cv2.resize(crop, (CROP, CROP), interpolation=cv2.INTER_AREA)
            rows.append(small.astype(np.float32).ravel() / 255.0)
        labels = self.model.predict(np.asarray(rows))
        return [int(v) != 0 for v in labels]


def annotate(frame: Any, spots: list[Spot], occupied: list[bool]) -> bytes:
    import cv2

    out = frame.copy()
    for s, occ in zip(spots, occupied, strict=True):
        color = (40, 40, 230) if occ else (60, 190, 60)  # BGR: red occupied, green free
        cv2.rectangle(out, (s.x, s.y), (s.x + s.w, s.y + s.h), color, 2)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise RuntimeError("jpeg encode failed")
    return buf.tobytes()


@dataclass
class Snapshot:
    occupied: int
    free: int
    total: int
    spots: list[bool]
    video_time_s: float
    updated_at: float  # unix seconds
    jpeg: bytes = field(repr=False)


@dataclass(frozen=True)
class LotConfig:
    key: str
    name: str
    video: Path
    mask: Path


def discover_lots(root: Path) -> list[LotConfig]:
    if not root.is_dir():
        return []
    lots = []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        if (d / VIDEO_FILE).is_file() and (d / MASK_FILE).is_file():
            name = (d / "name.txt").read_text("utf-8").strip() if (d / "name.txt").is_file() else d.name
            lots.append(LotConfig(d.name, name, d / VIDEO_FILE, d / MASK_FILE))
    return lots


class SpotMonitor:
    """Loops one lot's video and keeps the latest classification in memory."""

    def __init__(self, lot: LotConfig, classifier: SpotClassifier, *, interval_s: float = 2.0) -> None:
        self.lot = lot
        self.classifier = classifier
        self.interval_s = interval_s
        self.spots: list[Spot] = []
        self.latest: Snapshot | None = None
        self.history: list[tuple[float, int]] = []
        self.error: str | None = None
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name=f"spots-{self.lot.key}")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def _open(self) -> tuple[Any, float, int]:
        import cv2

        mask = cv2.imread(str(self.lot.mask), cv2.IMREAD_GRAYSCALE)
        if mask is None:
            raise RuntimeError("mask not readable")
        cap = cv2.VideoCapture(str(self.lot.video))
        if not cap.isOpened():
            raise RuntimeError("video not readable")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if mask.shape[:2] != (h, w):
            mask = cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST)
        self.spots = spots_from_mask(mask)
        return cap, fps, frames

    def step(self, cap: Any, fps: float, frames: int, video_t: float) -> Snapshot:
        """Classify the frame at ``video_t`` (wrapping at the end). Blocking; run in a thread."""
        import cv2

        idx = int(video_t * fps) % max(frames, 1)
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError("frame read failed")
        occ = self.classifier.occupied(frame, self.spots)
        n = sum(occ)
        return Snapshot(n, len(occ) - n, len(occ), occ, idx / fps, time.time(), annotate(frame, self.spots, occ))

    async def _loop(self) -> None:
        cap = None
        pending: asyncio.Future[Snapshot] | None = None
        try:
            cap, fps, frames = await asyncio.to_thread(self._open)
            started = time.monotonic()
            while True:
                try:
                    pending = asyncio.ensure_future(
                        asyncio.to_thread(self.step, cap, fps, frames, time.monotonic() - started)
                    )
                    snap = await asyncio.shield(pending)
                    self.latest = snap
                    self.error = None
                    self.history.append((snap.updated_at, snap.occupied))
                    del self.history[:-HISTORY]
                except Exception as exc:  # keep the last snapshot; it goes stale on its own
                    log.warning("spot monitor %s: %s", self.lot.key, exc)
                    self.error = str(exc)
                await asyncio.sleep(self.interval_s)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("spot monitor %s failed to start", self.lot.key)
            self.error = str(exc)
        finally:
            # A cancelled to_thread keeps running; never release the capture under it.
            if pending is not None and not pending.done():
                await asyncio.wait([pending])
            if cap is not None:
                cap.release()


def build_monitors(root: Path, *, interval_s: float) -> dict[str, SpotMonitor]:
    model_path = root / MODEL_FILE
    lots = discover_lots(root)
    if not lots or not model_path.is_file():
        log.info("no parking-spot lots configured under %s", root)
        return {}
    classifier = SpotClassifier(load_model(model_path))
    return {lot.key: SpotMonitor(lot, classifier, interval_s=interval_s) for lot in lots}
