"""Point-in-time event selection and spatial features."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import asin, cos, exp, radians, sin, sqrt


@dataclass(frozen=True)
class Event:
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
    """One-at-a-time sensitivity, not SHAP or causal attribution."""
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


def distance_to_route_m(lat: float, lon: float, route: tuple[tuple[float, float], ...]) -> float:
    """Approximate meter distance to a WGS84 polyline using a local tangent plane."""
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


def event_activation(event: Event, at: datetime, lat: float, lon: float) -> EventActivation:
    """Apply the owner-approved event window and attendance radius to one event."""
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
    window_end = None if event.ends_at is None else event.ends_at + timedelta(minutes=60)
    if not event.source_coverage_verified:
        activation = None
    elif event.known_at > at:
        activation = 0.0
    elif event.cancelled:
        activation = 0.0
    elif window_end is None:
        activation = None
    else:
        activation = float(window_start <= at < window_end and distance <= radius)
    return EventActivation(
        event.key, activation, radius, uncertain, distance, window_start, window_end
    )
