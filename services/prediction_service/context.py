"""Point-in-time event selection and spatial features."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import asin, cos, exp, radians, sin, sqrt

# Fallback assumption (not verified municipal data): an event with a start time but no end time is
# treated as lasting at most this many minutes after it starts.
DEFAULT_UNKNOWN_END_FALLBACK_MINUTES = 120


@dataclass(frozen=True)
class Event:
    """A city event that may affect parking demand: when we learned about it, when it starts and
    ends, where it is, and optional attendance, route and cancelled flag.
    """

    key: str
    known_at: datetime
    starts_at: datetime
    ends_at: datetime | None
    lat: float
    lon: float
    cancelled: bool = False
    attendance: int | None = None
    route: tuple[tuple[float, float], ...] | None = None
    source_coverage_verified: bool = True


def distance_m(lat: float, lon: float, other_lat: float, other_lon: float) -> float:
    """Return the distance in metres between two latitude/longitude points (haversine formula, straight
    line over the Earth's surface).
    """
    a, b = radians(lat), radians(other_lat)
    h = sin((b - a) / 2) ** 2 + cos(a) * cos(b) * sin(radians(other_lon - lon) / 2) ** 2
    return 12742000 * asin(sqrt(min(1, max(0, h))))


def event_pressure(
    events: list[Event],
    issued_at: datetime,
    arrival_at: datetime,
    lat: float,
    lon: float,
) -> float:
    """Return a score of how much city events push parking demand near a point.

    Only the latest version of each event that was known by `issued_at` is used, so the future is
    never used. Cancelled events are skipped. The farther an event is from the point, the less it
    counts (the weight falls off with distance).
    """
    latest: dict[str, Event] = {}
    for event in events:
        if event.known_at <= issued_at and (
            event.key not in latest or latest[event.key].known_at < event.known_at
        ):
            latest[event.key] = event
    return sum(
        exp(-distance_m(lat, lon, e.lat, e.lon) / 650)
        for e in latest.values()
        if not e.cancelled
        and e.starts_at <= arrival_at
        and (e.ends_at is None or arrival_at <= e.ends_at)
    )


def explain_scenario(predict: object, features: dict, reference: dict) -> list[tuple[str, float]]:
    """Show which inputs change the prediction most, by changing one input at a time to its reference
    value.

    Returns (feature, change) pairs, biggest change first. It is a simple "what if" check, not SHAP
    and not a proof of cause.
    """
    base = float(predict(features))  # type: ignore[operator]
    return sorted(
        [
            (key, base - float(predict({**features, key: value})))  # type: ignore[operator]
            for key, value in reference.items()
        ],
        key=lambda pair: abs(pair[1]),
        reverse=True,
    )


@dataclass(frozen=True)
class EventActivation:
    """Per-event spatial and temporal activation; never a parking probability adjustment."""

    event_key: str
    activation: float | None
    radius_m: float
    attendance_uncertain: bool
    distance_m: float
    window_starts_at: datetime
    window_ends_at: datetime | None


@dataclass(frozen=True)
class EventImpactFeatures:
    """Aggregated event context for one lot and one forecast target time."""

    event_active: bool | None
    active_event_count: int
    large_event_count: int
    nearest_event_distance_m: float | None
    event_phase: str | None
    minutes_to_event_start: float | None
    minutes_since_event_end: float | None
    total_known_expected_attendance: int
    unknown_attendance_event_count: int
    affected_parking_capacity: int
    overlapping_event_count: int
    event_source_coverage: str


def distance_to_route_m(lat: float, lon: float, route: tuple[tuple[float, float], ...]) -> float:
    """Return the approximate distance in metres from a point to a route line (a list of points).

    It uses a flat local map around the point, which is accurate enough for short distances.
    """
    if len(route) < 2:
        raise ValueError("route geometry must contain at least two coordinates")
    latitude_scale = 111_320.0
    longitude_scale = latitude_scale * cos(radians(lat))
    point_x, point_y = lon * longitude_scale, lat * latitude_scale
    best = float("inf")
    for (lat1, lon1), (lat2, lon2) in zip(route, route[1:], strict=False):
        x1, y1 = lon1 * longitude_scale, lat1 * latitude_scale
        x2, y2 = lon2 * longitude_scale, lat2 * latitude_scale
        dx, dy = x2 - x1, y2 - y1
        length_squared = dx * dx + dy * dy
        fraction = (
            0.0
            if length_squared == 0
            else max(0.0, min(1.0, ((point_x - x1) * dx + (point_y - y1) * dy) / length_squared))
        )
        best = min(
            best, sqrt((point_x - x1 - fraction * dx) ** 2 + (point_y - y1 - fraction * dy) ** 2)
        )
    return best


def estimated_event_end(
    event: Event, fallback_minutes: int = DEFAULT_UNKNOWN_END_FALLBACK_MINUTES
) -> datetime | None:
    """Return the effective end of an event's impact window, or None if it cannot be known.

    A known end time gives the end plus the usual 60 minute tail. If the end is missing, the end is
    estimated as start + `fallback_minutes` (an assumption, not verified data).
    """
    if event.starts_at is None:
        return None
    if event.ends_at is not None:
        return event.ends_at + timedelta(minutes=60)
    return event.starts_at + timedelta(minutes=fallback_minutes)


def event_activation(
    event: Event,
    at: datetime,
    lat: float,
    lon: float,
    unknown_end_fallback_minutes: int = DEFAULT_UNKNOWN_END_FALLBACK_MINUTES,
) -> EventActivation:
    """Decide how active one event is at a given time and place.

    It uses the approved rules: a time window around the event, and a radius that depends on the
    expected crowd (1,000 m, or 2,000 m for crowds over 8,000; 1,000 m if the crowd is unknown).
    Raises ValueError for times without timezone, an end before the start, or a negative crowd.
    """
    for value in (event.known_at, event.starts_at, at):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("event timestamps and query time must be timezone-aware")
    if event.ends_at is not None and (
        event.ends_at.tzinfo is None or event.ends_at.utcoffset() is None
    ):
        raise ValueError("event timestamps and query time must be timezone-aware")
    if event.ends_at is not None and event.ends_at < event.starts_at:
        raise ValueError("event end must not precede event start")
    if event.attendance is not None and event.attendance < 0:
        raise ValueError("expected attendance must be nonnegative")
    uncertain = event.attendance is None
    if event.attendance is None:
        radius = 1000.0
    else:
        radius = 1000.0 if event.attendance <= 8000 else 2000.0
    distance = (
        distance_to_route_m(lat, lon, event.route)
        if event.route is not None
        else distance_m(lat, lon, event.lat, event.lon)
    )
    window_start = event.starts_at - timedelta(minutes=90)
    window_end = estimated_event_end(event, unknown_end_fallback_minutes)
    if not event.source_coverage_verified:
        activation = None
    elif event.known_at > at:
        activation = 0.0
    elif event.cancelled:
        activation = 0.0
    elif event.ends_at is None and at < event.starts_at:
        activation = float(window_start <= at and distance <= radius)
    elif event.ends_at is None and at < window_end:
        activation = None  # inside the estimated window: end time is unverified, stay uncertain
    elif event.ends_at is None:
        activation = 0.0  # estimated window has passed
    else:
        activation = float(window_start <= at < window_end and distance <= radius)
    return EventActivation(
        event.key, activation, radius, uncertain, distance, window_start, window_end
    )


def aggregate_event_impact(
    events: list[Event],
    *,
    issued_at: datetime,
    arrival_at: datetime,
    lat: float,
    lon: float,
    lot_capacity: int | None = None,
    source_coverage_verified: bool = False,
    unknown_end_fallback_minutes: int = DEFAULT_UNKNOWN_END_FALLBACK_MINUTES,
) -> EventImpactFeatures:
    """Summarise all events that matter for one lot and one arrival time.

    Only events that were already published at `issued_at` are used. The result is a set of event
    features, not a change to the parking probability. If an end time or source coverage is unknown,
    the value stays "unknown" instead of being turned into zero.
    """
    if issued_at.tzinfo is None or arrival_at.tzinfo is None:
        raise ValueError("issuance and arrival timestamps must be timezone-aware")
    latest: dict[str, Event] = {}
    for event in events:
        if event.known_at <= issued_at and (
            event.key not in latest or latest[event.key].known_at < event.known_at
        ):
            latest[event.key] = event

    confirmed: list[tuple[Event, float, str]] = []
    uncertain_nearby = False
    unknown_attendance_count = 0
    nearby_distances: list[float] = []
    upcoming: list[tuple[float, float]] = []
    recent_ended: list[tuple[float, float]] = []
    for event in latest.values():
        if event.cancelled or event.starts_at is None:
            continue  # cancelled, or no start time: never invent one
        activation = event_activation(event, arrival_at, lat, lon, unknown_end_fallback_minutes)
        distance = activation.distance_m
        radius = activation.radius_m
        if distance <= radius:
            nearby_distances.append(distance)
        impact_start = activation.window_starts_at
        impact_end = activation.window_ends_at
        # impact_end is never None here: known end + 60 min, or start + fallback minutes.
        in_or_near_time = arrival_at >= impact_start and arrival_at < impact_end
        if distance <= radius and arrival_at < impact_start:
            upcoming.append(((impact_start - arrival_at).total_seconds() / 60, distance))
        if distance <= radius and arrival_at >= impact_end:
            recent_ended.append(((arrival_at - impact_end).total_seconds() / 60, distance))
        if distance > radius or not in_or_near_time:
            continue
        # An estimated end is not a verified end: stay uncertain, never "confirmed".
        unknown_end_during_or_after = event.ends_at is None and arrival_at >= event.starts_at
        if not event.source_coverage_verified or unknown_end_during_or_after:
            uncertain_nearby = True
            unknown_attendance_count += int(event.attendance is None)
            continue
        phase = (
            "pre"
            if arrival_at < event.starts_at
            else "post"
            if event.ends_at is not None and arrival_at >= event.ends_at
            else "during"
        )
        confirmed.append((event, distance, phase))

    active_count = len(confirmed)
    active = (
        True
        if active_count
        else (None if uncertain_nearby or not source_coverage_verified else False)
    )
    nearest_phase = min(confirmed, key=lambda item: item[1])[2] if confirmed else None
    nearest_upcoming = min(upcoming, default=None)
    nearest_ended = min(recent_ended, default=None)
    known_attendance = sum(event.attendance or 0 for event, _, _ in confirmed)
    unknown_attendance = sum(event.attendance is None for event, _, _ in confirmed)
    return EventImpactFeatures(
        event_active=active,
        active_event_count=active_count,
        large_event_count=sum(
            event.attendance is not None and event.attendance > 8000 for event, _, _ in confirmed
        ),
        nearest_event_distance_m=min(nearby_distances) if nearby_distances else None,
        event_phase=nearest_phase,
        minutes_to_event_start=nearest_upcoming[0] if nearest_upcoming else None,
        minutes_since_event_end=nearest_ended[0] if nearest_ended else None,
        total_known_expected_attendance=known_attendance,
        unknown_attendance_event_count=unknown_attendance + unknown_attendance_count,
        affected_parking_capacity=(lot_capacity or 0) if active_count else 0,
        overlapping_event_count=max(0, active_count - 1),
        event_source_coverage=(
            "unknown" if uncertain_nearby or not source_coverage_verified else "verified"
        ),
    )
