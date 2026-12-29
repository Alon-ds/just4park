"""Exercise real YOLO tracking and virtual gate crossings on Intel's sample video.

The fixed horizontal line at y=0.25 was verified on the pinned road clip in
Actions run 46586844031. This is a virtual crossing test, not proof of accuracy
at a physical parking entrance. Deterministic tests verify exact event counts.
"""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from services.cv_edge_service.gate import CrossingEvent, Detection, GateCounter, GateLine, Point
from services.cv_edge_service.runs import Run, process_video
from services.shared.config import settings

pytestmark = pytest.mark.yolo


def test_yolo_tracks_vehicles_in_the_sample_video() -> None:
    pytest.importorskip("ultralytics")
    sample = Path(settings.CV_SAMPLE_VIDEO)
    if not sample.is_file():
        pytest.skip("sample video missing: run scripts/data_import/fetch_cv_sample.py")
    from services.cv_edge_service.detector import YoloDetector

    try:
        real_detector = YoloDetector(settings.CV_MODEL)
    except Exception as exc:  # weights not on disk and no network
        pytest.skip(f"YOLO weights unavailable: {exc}")

    class RecordingDetector:
        def __init__(self) -> None:
            self.vehicle_frames = 0
            self.track_ids: set[int] = set()

        def track(self, frame: Any) -> list[Detection]:
            detections = real_detector.track(frame)
            tracked = [det for det in detections if det.track_id is not None]
            if tracked:
                self.vehicle_frames += 1
            self.track_ids.update(det.track_id for det in tracked if det.track_id is not None)
            return detections

    detector = RecordingDetector()
    counter = GateCounter(GateLine(Point(0.0, 0.25), Point(1.0, 0.25)))
    events: list[CrossingEvent] = []

    async def on_event(event: CrossingEvent) -> None:
        events.append(event)

    run = Run(id="t", owner_id="t", lot_id="t", video_id="sample", realtime=False)
    asyncio.run(process_video(sample, detector, counter, run, on_event, frame_stride=2))
    assert run.frames_done > 0, "The sample video could not be decoded"
    assert detector.vehicle_frames >= 2, "YOLO did not detect vehicles across multiple frames"
    assert detector.track_ids, "YOLO/ByteTrack did not produce any tracked vehicle IDs"
    assert events, "Real tracked vehicles did not cross the fixed virtual gate"
    assert all(event.track_id in detector.track_ids for event in events)
    print(f"Real gate events delivered by process_video: {len(events)}")
