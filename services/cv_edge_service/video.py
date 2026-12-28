"""Video access and frame annotation (OpenCV)."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from services.cv_edge_service.gate import Detection, GateLine

JPEG_QUALITY = 70
PREVIEW_WIDTH = 640


@dataclass(frozen=True)
class VideoInfo:
    """Basic facts about a video: frame rate, number of frames, width and height."""

    fps: float
    frame_count: int
    width: int
    height: int


class VideoError(Exception):
    """A video cannot be opened, read or encoded."""

    pass


@contextmanager
def open_video(path: Path) -> Iterator[tuple[Any, VideoInfo]]:
    """Open a video file for reading and give the capture with its VideoInfo (an invalid frame rate
    becomes 25). The capture is released when done.
    """
    import cv2

    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise VideoError("cannot open video")
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        info = VideoInfo(
            fps=fps if 0 < fps < 240 else 25.0,
            frame_count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0),
            width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0),
            height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0),
        )
        if info.width == 0 or info.height == 0:
            raise VideoError("video has no frames")
        yield cap, info
    finally:
        cap.release()


def probe(path: Path) -> VideoInfo:
    """Video metadata; raises VideoError unless a first frame can be decoded."""
    with open_video(path) as (cap, info):
        ok, _ = cap.read()
        if not ok:
            raise VideoError("video has no frames")
        return info


def _resize(frame: Any) -> Any:
    """Shrink a frame to the preview width, keeping the proportions; a smaller frame is returned as
    is.
    """
    import cv2

    h, w = frame.shape[:2]
    if w <= PREVIEW_WIDTH:
        return frame
    return cv2.resize(frame, (PREVIEW_WIDTH, int(h * PREVIEW_WIDTH / w)))


def encode_jpeg(frame: Any) -> bytes:
    """Encode a frame as a JPEG (resized to the preview width)."""
    import cv2

    ok, buf = cv2.imencode(".jpg", _resize(frame), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise VideoError("cannot encode frame")
    return bytes(buf.tobytes())


def first_frame_jpeg(path: Path) -> bytes:
    """The first frame of a video as a JPEG, used to draw the gate line on."""
    with open_video(path) as (cap, _):
        ok, frame = cap.read()
        if not ok:
            raise VideoError("video has no frames")
        return encode_jpeg(frame)


def annotate(frame: Any, line: GateLine, detections: list[Detection]) -> bytes:
    """JPEG of the frame with the gate line and the vehicle boxes drawn on it.

    Only boxes and track numbers are drawn: no plates or faces are read or stored.
    """
    import cv2

    img = frame.copy()
    h, w = img.shape[:2]
    a = (int(line.a.x * w), int(line.a.y * h))
    b = (int(line.b.x * w), int(line.b.y * h))
    cv2.line(img, a, b, (0, 200, 255), 3)
    for det in detections:
        x1, y1, x2, y2 = det.box
        p1, p2 = (int(x1 * w), int(y1 * h)), (int(x2 * w), int(y2 * h))
        cv2.rectangle(img, p1, p2, (80, 220, 80), 2)
        if det.track_id is not None:
            cv2.putText(
                img,
                f"#{det.track_id}",
                (p1[0], max(p1[1] - 6, 12)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (80, 220, 80),
                2,
            )
    return encode_jpeg(img)
