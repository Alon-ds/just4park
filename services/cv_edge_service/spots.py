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
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

CROP = 15
MODEL_FILE = "model.p"
VIDEO_FILE = "video.mp4"
MASK_FILE = "mask.png"
MODEL_OVERRIDE = "model.p"  # optional per-lot model, takes precedence over the shared one
REF_FILE = "ref.png"  # optional: frame the mask was drawn on; enables drift stabilisation
ALIGN_SCALE = 0.25
HISTORY = 120
JPEG_QUALITY = 75


@dataclass(frozen=True)
class Spot:
    """A parking space: the top-left corner and the size of its rectangle in the frame."""

    x: int
    y: int
    w: int
    h: int


def spots_from_mask(mask: Any) -> list[Spot]:
    """One spot per connected white region of a single-channel mask, ordered top-left first."""
    import cv2

    _, binary = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)
    n, _, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=4, ltype=cv2.CV_32S)
    spots = [
        Spot(int(stats[i, 0]), int(stats[i, 1]), int(stats[i, 2]), int(stats[i, 3]))
        for i in range(1, n)
        if stats[i, 2] >= 3 and stats[i, 3] >= 3
    ]
    return sorted(spots, key=lambda s: (s.y, s.x))


class NumpyRbfSvc:
    """An RBF SVC exported to plain arrays (model.npz), so serving needs only numpy.

    decision(x) = sum_i dual_coef_i * exp(-gamma * |sv_i - x|^2) + intercept; class 1 when > 0.
    """

    def __init__(
        self, sv: Any, dual_coef: Any, intercept: float, gamma: float, crop_size: tuple[int, int]
    ) -> None:
        """Build the classifier from the support vectors, coefficients, intercept and gamma of a
        trained SVC, and the crop size it was trained with.
        """
        import numpy as np

        self.sv = np.asarray(sv, dtype=np.float32)
        self.sv_sq = (self.sv**2).sum(axis=1)
        self.dual_coef = np.asarray(dual_coef, dtype=np.float32).ravel()
        self.intercept = float(intercept)
        self.gamma = float(gamma)
        self.crop_size = crop_size

    def predict(self, rows: Any) -> Any:
        """Classify the rows with an RBF-kernel SVM computed with NumPy only: the kernel between
        each row and the support vectors, then the sign of the weighted sum. Returns 1 for
        occupied and 0 for empty.
        """
        import numpy as np

        x = np.asarray(rows, dtype=np.float32)
        d2 = (x**2).sum(axis=1)[:, None] + self.sv_sq[None, :] - 2.0 * x @ self.sv.T
        k = np.exp(-self.gamma * np.maximum(d2, 0.0))
        return (k @ self.dual_coef + self.intercept > 0).astype(int)

    @classmethod
    def load(cls, path: Path) -> "NumpyRbfSvc":
        """Load the model from an .npz file (arrays only, no pickle, so loading cannot run code)."""
        import numpy as np

        with np.load(path, allow_pickle=False) as z:
            cw, ch = (int(v) for v in z["crop_size"])
            return cls(z["sv"], z["dual_coef"], float(z["intercept"]), float(z["gamma"]), (cw, ch))


def export_svc(model: Any, path: Path) -> None:
    """Write a fitted binary sklearn SVC(kernel="rbf") as model.npz for NumpyRbfSvc."""
    import numpy as np

    gamma = model._gamma if hasattr(model, "_gamma") else model.gamma
    np.savez_compressed(
        path,
        sv=model.support_vectors_.astype(np.float32),
        dual_coef=model.dual_coef_[0].astype(np.float32),
        intercept=np.float64(model.intercept_[0]),
        gamma=np.float64(gamma),
        crop_size=np.asarray(getattr(model, "crop_size", (CROP, CROP)), dtype=np.int64),
    )


def load_model(path: Path) -> Any:
    """Load a classifier: an .npz file as the NumPy classifier, anything else as a project-owned
    pickle (which can run code, so it must never be a user upload).
    """
    if path.suffix == ".npz":
        return NumpyRbfSvc.load(path)  # no code execution, no scikit-learn needed
    # The pickle is a project-owned artifact (never user-uploaded): unpickling runs code.
    with path.open("rb") as fh:
        return pickle.load(fh)  # noqa: S301


class SpotClassifier:
    """Wraps the 15x15-crop classifier. ``predict`` takes a matrix of flattened crops."""

    def __init__(self, model: Any) -> None:
        """Wrap a trained model and read its crop size (width, height); a model without one uses
        the original 15 by 15.
        """
        self.model = model
        # Models trained here carry their crop size (w, h); the original park vc model is 15x15.
        cw, ch = getattr(model, "crop_size", (CROP, CROP))
        self.crop_size = (int(cw), int(ch))

    def occupied(self, frame: Any, spots: list[Spot]) -> list[bool]:
        """For each parking space, cut its crop from the frame, resize it to the crop size, scale
        it to 0-1 and classify it. Returns True for each occupied space.
        """
        import cv2
        import numpy as np

        if not spots:
            return []
        h, w = frame.shape[:2]
        rows = []
        for s in spots:
            crop = frame[max(0, s.y) : min(h, s.y + s.h), max(0, s.x) : min(w, s.x + s.w)]
            if crop.size == 0:
                crop = np.zeros((self.crop_size[1], self.crop_size[0], 3), dtype=np.uint8)
            # INTER_AREA on [0,1] floats matches the skimage resize used in training
            # on >99% of crops (checked on the bundled sample video).
            small = cv2.resize(crop, self.crop_size, interpolation=cv2.INTER_AREA)
            rows.append(small.astype(np.float32).ravel() / 255.0)
        labels = self.model.predict(np.asarray(rows))
        return [int(v) != 0 for v in labels]


def draw_overlay(frame: Any, spots: list[Spot], occupied: list[bool], warp: Any = None) -> Any:
    """Free spots: filled green; occupied: red outline; free count in the corner.

    ``warp`` (2x3, reference -> frame coordinates) places the reference-frame boxes on a
    frame from a drifting camera without resampling the frame itself.
    """
    import cv2
    import numpy as np

    out = frame.copy()
    corners = np.array(
        [[[s.x, s.y], [s.x + s.w, s.y], [s.x + s.w, s.y + s.h], [s.x, s.y + s.h]] for s in spots],
        dtype=np.float32,
    ).reshape(-1, 1, 2)
    warped: Any = corners
    if warp is not None and len(spots):
        warped = cv2.transform(corners, warp)
    polys = [p.reshape(4, 2).round().astype(np.int32) for p in warped.reshape(-1, 4, 1, 2)]
    fill = out.copy()
    free_polys = [p for p, occ in zip(polys, occupied, strict=True) if not occ]
    if free_polys:
        cv2.fillPoly(fill, free_polys, (60, 200, 60))
    out = cv2.addWeighted(fill, 0.45, out, 0.55, 0)
    thick = max(1, round(out.shape[1] / 960))
    for p, occ in zip(polys, occupied, strict=True):
        color = (40, 40, 230) if occ else (40, 230, 40)  # BGR
        cv2.polylines(out, [p], True, color, thick if occ else thick + 1, cv2.LINE_AA)
    free = len(occupied) - sum(occupied)
    label = f"FREE {free} / {len(occupied)}"
    scale = out.shape[1] / 900
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 2 * thick)
    cv2.rectangle(out, (8, 8), (24 + tw, 24 + th + 8), (0, 0, 0), -1)
    cv2.putText(
        out,
        label,
        (16, 16 + th),
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        (60, 230, 60),
        2 * thick,
        cv2.LINE_AA,
    )
    return out


def annotate(frame: Any, spots: list[Spot], occupied: list[bool], warp: Any = None) -> bytes:
    """Draw the spots on the frame (free in green, occupied in red) and encode it as a JPEG."""
    import cv2

    out = draw_overlay(frame, spots, occupied, warp)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise RuntimeError("jpeg encode failed")
    return buf.tobytes()


@dataclass
class Snapshot:
    """One reading of a lot: the counts of occupied, free and total spots, the state of each spot,
    the video time, the time of the reading and the annotated JPEG.
    """

    occupied: int
    free: int
    total: int
    spots: list[bool]
    video_time_s: float
    updated_at: float  # unix seconds
    jpeg: bytes = field(repr=False)


@dataclass(frozen=True)
class LotConfig:
    """The files of one lot: its key and name, the video, the mask, and the optional reference
    frame and per-lot model.
    """

    key: str
    name: str
    video: Path
    mask: Path
    ref: Path | None = None
    model: Path | None = None


class Stabilizer:
    """Undo camera drift (e.g. a hovering drone): warp each frame onto the reference frame."""

    def __init__(self, ref_bgr: Any) -> None:
        """Keep the reference frame (prepared for alignment) that every frame is aligned to."""
        self.ref = self._prep(ref_bgr)
        self.warp: Any = None

    @staticmethod
    def _prep(img: Any) -> Any:
        """Prepare an image for alignment: gray, reduced in size and blurred."""
        import cv2
        import numpy as np

        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, None, fx=ALIGN_SCALE, fy=ALIGN_SCALE, interpolation=cv2.INTER_AREA)
        return cv2.GaussianBlur(g, (5, 5), 0).astype(np.float32)

    def full_warp(self) -> Any:
        """The latest reference -> frame affine at full resolution (None before the first fit)."""
        if self.warp is None:
            return None
        full = self.warp.copy()
        full[:, 2] /= ALIGN_SCALE
        return full

    def __call__(self, frame: Any) -> Any:
        """Align a frame to the reference frame (to undo camera drift) with an ECC transform, and
        return it warped. If the alignment fails it keeps the previous transform, or returns the
        frame as it is.
        """
        import cv2
        import numpy as np

        warp = np.eye(2, 3, dtype=np.float32) if self.warp is None else self.warp.copy()
        try:
            # The stubs have no overload with both an optional mask and gaussFiltSize,
            # though OpenCV accepts None there to mean "no mask".
            _, warp = cv2.findTransformECC(  # type: ignore[call-overload]
                self.ref,
                self._prep(frame),
                warp,
                cv2.MOTION_AFFINE,
                (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 50, 1e-4),
                None,
                1,
            )
        except cv2.error:
            if self.warp is None:
                return frame
            warp = self.warp
        self.warp = warp
        full = warp.copy()
        full[:, 2] /= ALIGN_SCALE
        h, w = frame.shape[:2]
        return cv2.warpAffine(frame, full, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)


def discover_lots(root: Path) -> list[LotConfig]:
    """Find the lots in a folder: every sub-folder with a video and a mask is a lot, with an
    optional name, reference frame and its own model.
    """
    if not root.is_dir():
        return []
    lots = []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        if (d / VIDEO_FILE).is_file() and (d / MASK_FILE).is_file():
            name = (
                (d / "name.txt").read_text("utf-8").strip()
                if (d / "name.txt").is_file()
                else d.name
            )
            ref = d / REF_FILE if (d / REF_FILE).is_file() else None
            model = next((d / f for f in ("model.npz", MODEL_OVERRIDE) if (d / f).is_file()), None)
            lots.append(LotConfig(d.name, name, d / VIDEO_FILE, d / MASK_FILE, ref, model))
    return lots


class SpotMonitor:
    """Loops one lot's video and keeps the latest classification in memory."""

    def __init__(
        self, lot: LotConfig, classifier: SpotClassifier, *, interval_s: float = 2.0
    ) -> None:
        """Create the monitor of one lot with its classifier and the interval between readings."""
        self.lot = lot
        self.classifier = classifier
        self.interval_s = interval_s
        self.spots: list[Spot] = []
        self.latest: Snapshot | None = None
        self.history: list[tuple[float, int]] = []
        self.error: str | None = None
        self.stabilize: Stabilizer | None = None
        self.started: float | None = None  # time.monotonic() at video time 0
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        """Start the background loop that reads the lot (once)."""
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name=f"spots-{self.lot.key}")

    async def stop(self) -> None:
        """Stop the background loop and wait for it to end."""
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def _open(self) -> tuple[Any, float, int]:
        """Open the video and the mask, find the spots, and prepare the stabilizer when a reference
        frame exists. Returns the capture, its frame rate and number of frames.
        """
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
        if self.lot.ref is not None:
            ref = cv2.imread(str(self.lot.ref))
            if ref is not None:
                if ref.shape[:2] != (h, w):
                    ref = cv2.resize(ref, (w, h), interpolation=cv2.INTER_AREA)
                self.stabilize = Stabilizer(ref)
        return cap, fps, frames

    def step(self, cap: Any, fps: float, frames: int, video_t: float) -> Snapshot:
        """Classify the frame at ``video_t`` (wrapping at the end). Blocking; run in a thread."""
        import cv2

        idx = int(video_t * fps) % max(frames, 1)
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError("frame read failed")
        if self.stabilize is not None:
            frame = self.stabilize(frame)
        occ = self.classifier.occupied(frame, self.spots)
        n = sum(occ)
        return Snapshot(
            n, len(occ) - n, len(occ), occ, idx / fps, time.time(), annotate(frame, self.spots, occ)
        )

    async def _loop(self) -> None:
        """The background loop: read the next frame of the (replayed) video every interval,
        classify it, and keep the latest snapshot and a short history. An error is kept as the
        status and does not stop the loop.
        """
        cap = None
        pending: asyncio.Future[Snapshot] | None = None
        try:
            cap, fps, frames = await asyncio.to_thread(self._open)
            started = time.monotonic()
            self.started = started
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
    """Create a monitor for every lot in the folder. A lot whose model cannot be loaded is skipped
    and never stops the service.
    """

    def safe_load(path: Path) -> SpotClassifier | None:
        """Load a model, or return None (and log the problem) when it cannot be loaded."""
        # A broken or unloadable model disables that lot, never the whole service.
        try:
            return SpotClassifier(load_model(path))
        except Exception:
            log.exception("cannot load parking-spot model %s", path)
            return None

    shared_path = root / MODEL_FILE
    shared = safe_load(shared_path) if shared_path.is_file() else None
    monitors = {}
    for lot in discover_lots(root):
        classifier = safe_load(lot.model) if lot.model else shared
        if classifier is None:
            log.warning(
                "lot %s has no model (neither %s nor a per-lot model.p)", lot.key, shared_path
            )
            continue
        monitors[lot.key] = SpotMonitor(lot, classifier, interval_s=interval_s)
    if not monitors:
        log.info("no parking-spot lots configured under %s", root)
    return monitors


STREAM_FPS = 10.0
STREAM_WIDTH = 1280


def mjpeg_frames(
    monitor: SpotMonitor, *, fps: float = STREAM_FPS, width: int = STREAM_WIDTH
) -> Iterator[bytes]:
    """Endless multipart/x-mixed-replace parts: the lot video playing in sync with the
    monitor's clock, with its latest per-spot result drawn on every frame. Blocking;
    serve it from a thread (StreamingResponse does that for sync iterators)."""
    import cv2

    cap = cv2.VideoCapture(str(monitor.lot.video))
    try:
        vfps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        frames = max(int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0), 1)
        pos = -1
        while True:
            tick = time.monotonic()
            started = monitor.started if monitor.started is not None else tick
            target = int((tick - started) * vfps) % frames
            if target <= pos or target - pos > 15:
                cap.set(cv2.CAP_PROP_POS_FRAMES, target)
            else:
                for _ in range(target - pos - 1):
                    cap.grab()
            ok, frame = cap.read()
            pos = target
            if not ok:
                pos = -1
                time.sleep(0.05)
                continue
            snap = monitor.latest
            if snap is not None and len(snap.spots) == len(monitor.spots):
                warp = monitor.stabilize.full_warp() if monitor.stabilize is not None else None
                frame = draw_overlay(frame, monitor.spots, snap.spots, warp)
            if frame.shape[1] > width:
                frame = cv2.resize(
                    frame,
                    (width, round(frame.shape[0] * width / frame.shape[1])),
                    interpolation=cv2.INTER_AREA,
                )
            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            if ok:
                data = buf.tobytes()
                yield (
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(data)).encode()
                    + b"\r\n\r\n"
                    + data
                    + b"\r\n"
                )
            time.sleep(max(0.0, 1.0 / fps - (time.monotonic() - tick)))
    finally:
        cap.release()
