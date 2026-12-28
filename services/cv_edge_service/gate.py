"""Gate-line crossing logic: turns tracked vehicle detections into entered/exited events.

Pure Python (no OpenCV / YOLO), so it is unit-tested with hand-written detections.
Coordinates are normalised to the frame: (0, 0) top-left, (1, 1) bottom-right.
"""

import uuid
from dataclasses import dataclass, field
from typing import Literal

# COCO class ids the pretrained YOLO model uses for vehicles.
VEHICLE_CLASSES: dict[int, str] = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

EventType = Literal["entered", "exited"]


@dataclass(frozen=True)
class Point:
    """A point in the frame, with x and y between 0 and 1 (0,0 is the top-left corner)."""

    x: float
    y: float


@dataclass(frozen=True)
class GateLine:
    """A virtual line across the gate.

    Moving from the line's right-hand side to its left-hand side (walking from ``a`` to ``b``,
    in image coordinates) is an entry; ``invert`` swaps the two directions.
    """

    a: Point
    b: Point
    invert: bool = False

    def __post_init__(self) -> None:
        """Reject a gate line whose two points are the same."""
        if self.length == 0:
            raise ValueError("gate line needs two different points")

    @property
    def length(self) -> float:
        """Length of the line in frame units."""
        return float(((self.b.x - self.a.x) ** 2 + (self.b.y - self.a.y) ** 2) ** 0.5)

    def offset(self, p: Point) -> float:
        """Signed distance of ``p`` from the line (frame units); the sign tells the side."""
        dx, dy = self.b.x - self.a.x, self.b.y - self.a.y
        return (dx * (p.y - self.a.y) - dy * (p.x - self.a.x)) / self.length

    def along(self, p: Point) -> float:
        """Position of ``p`` projected on the segment: 0 at ``a``, 1 at ``b``."""
        dx, dy = self.b.x - self.a.x, self.b.y - self.a.y
        return ((p.x - self.a.x) * dx + (p.y - self.a.y) * dy) / self.length**2

    def direction(self, from_side: int, to_side: int) -> EventType:
        """Whether a vehicle that moved from one side of the line to the other entered or exited.
        Going from the positive side to the negative side is an entry, and `invert` swaps the
        meaning.
        """
        entered = from_side > 0 and to_side < 0
        return "exited" if entered == self.invert else "entered"


@dataclass(frozen=True)
class Detection:
    """One detected vehicle in a frame: its track id (None if not tracked), class, confidence and
    bounding box.
    """

    track_id: int | None
    cls: int
    confidence: float
    box: tuple[float, float, float, float]  # x1, y1, x2, y2

    @property
    def center(self) -> Point:
        """The center point of the bounding box."""
        x1, y1, x2, y2 = self.box
        return Point((x1 + x2) / 2, (y1 + y2) / 2)


@dataclass(frozen=True)
class CrossingEvent:
    """A confirmed crossing of the gate line: the direction (entered or exited), the track, the
    confidence, the frame and video time, and a unique event id so that a retry is applied only
    once.
    """

    type: EventType
    track_id: int
    confidence: float
    frame_index: int
    video_time_s: float
    event_id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class _Track:
    """What the counter remembers about one tracked vehicle: the side of the line it is confirmed
    on, its last point, when it was last seen, and a pending side change waiting for
    confirmation.
    """

    side: int  # -1 / +1: the side of the line the vehicle is confirmed on
    last_point: Point
    last_seen: int
    pending_side: int = 0
    pending_frames: int = 0
    pending_conf: float = 0.0
    last_event_s: float | None = None


class GateCounter:
    """Counts each tracked vehicle once per crossing.

    Debouncing, so one car is one event:

    * ``min_confidence``: weaker detections are ignored.
    * ``margin``: a dead band either side of the line; a car standing on it changes nothing.
    * ``confirm_frames``: the new side must be seen in this many processed frames in a row.
    * ``cooldown_s``: after an event, the same track cannot emit again for this long; a car
      that bounces back across the line is counted only if it is still there afterwards.
    * The crossing must happen within the segment (``segment_slack`` beyond its ends), so cars
      passing beside the gate are not counted.

    A track seen for the first time only records its side: the counter never guesses where a
    car came from.
    """

    def __init__(
        self,
        line: GateLine,
        *,
        min_confidence: float = 0.4,
        margin: float = 0.02,
        confirm_frames: int = 2,
        cooldown_s: float = 2.0,
        segment_slack: float = 0.05,
        max_missing_frames: int = 60,
        classes: frozenset[int] = frozenset(VEHICLE_CLASSES),
    ) -> None:
        """Create a counter for one gate line. The settings reduce false counts: minimum detection
        confidence, a margin around the line, the number of frames a side change must last, a
        cooldown after an event, a slack at the line's ends, and how long a lost track is kept.
        """
        self.line = line
        self.min_confidence = min_confidence
        self.margin = margin
        self.confirm_frames = max(1, confirm_frames)
        self.cooldown_s = cooldown_s
        self.segment_slack = segment_slack
        self.max_missing_frames = max_missing_frames
        self.classes = classes
        self._tracks: dict[int, _Track] = {}

    def update(
        self, frame_index: int, video_time_s: float, detections: list[Detection]
    ) -> list[CrossingEvent]:
        """Process the detections of one frame, in order, and return the crossings that were
        confirmed in it. Detections without a track id, of a non-vehicle class or with low
        confidence are ignored.
        """
        events: list[CrossingEvent] = []
        for det in detections:
            if det.track_id is None or det.cls not in self.classes:
                continue
            if det.confidence < self.min_confidence:
                continue
            event = self._observe(det, det.track_id, frame_index, video_time_s)
            if event is not None:
                events.append(event)
        self._prune(frame_index)
        return events

    def _observe(
        self, det: Detection, track_id: int, frame_index: int, t: float
    ) -> CrossingEvent | None:
        """Update one vehicle's track from its detection. A crossing is reported only when the
        vehicle is clearly on the other side for the required number of frames, after the
        cooldown, and the crossing point is within the line's length.
        """
        p = det.center
        d = self.line.offset(p)
        side = 0 if abs(d) < self.margin else (1 if d > 0 else -1)
        track = self._tracks.get(track_id)
        if track is None:
            if side != 0:
                self._tracks[track_id] = _Track(side=side, last_point=p, last_seen=frame_index)
            return None
        track.last_seen = frame_index
        if side == 0:
            return None  # on the line: wait until it is clearly on one side
        if side == track.side:
            track.pending_side, track.pending_frames = 0, 0
            track.last_point = p
            return None

        if track.pending_side != side:
            track.pending_side, track.pending_frames, track.pending_conf = side, 0, 0.0
        track.pending_frames += 1
        track.pending_conf = max(track.pending_conf, det.confidence)
        if track.pending_frames < self.confirm_frames:
            return None
        if track.last_event_s is not None and t - track.last_event_s < self.cooldown_s:
            return None  # stays pending; emitted later if the car is still on this side

        crossing = Point((track.last_point.x + p.x) / 2, (track.last_point.y + p.y) / 2)
        within = -self.segment_slack <= self.line.along(crossing) <= 1 + self.segment_slack
        from_side = track.side
        track.side, track.last_point = side, p
        track.pending_side, track.pending_frames = 0, 0
        if not within:
            return None
        track.last_event_s = t
        return CrossingEvent(
            type=self.line.direction(from_side, side),
            track_id=track_id,
            confidence=round(track.pending_conf, 3),
            frame_index=frame_index,
            video_time_s=round(t, 3),
        )

    def _prune(self, frame_index: int) -> None:
        """Forget the tracks that were not seen for more than the allowed number of frames."""
        gone = [
            tid
            for tid, tr in self._tracks.items()
            if frame_index - tr.last_seen > self.max_missing_frames
        ]
        for tid in gone:
            del self._tracks[tid]
