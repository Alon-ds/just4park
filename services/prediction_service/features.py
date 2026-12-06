"""Feature engineering: GIS status → binary availability label, with freshness tracking."""

from datetime import UTC, datetime
from math import cos, pi, sin
from zoneinfo import ZoneInfo

JERUSALEM = ZoneInfo("Asia/Jerusalem")

# Hebrew status_chenyon → binary availability (True=available, False=unavailable, None=exclude).
# These are categorical labels from the GIS vendor, NOT measured occupancy percentages.
# A lot with status=None must be excluded from both training and inference.
STATUS_TO_AVAILABLE: dict[str, bool | None] = {
    "\u05e4\u05e0\u05d5\u05d9": True,  # \u05e4\u05e0\u05d5\u05d9 = vacant
    "\u05de\u05e2\u05d8": True,  # \u05de\u05e2\u05d8 = limited but available
    "\u05de\u05dc\u05d0": False,  # \u05de\u05dc\u05d0 = full
    "\u05e1\u05d2\u05d5\u05e8": None,  # \u05e1\u05d2\u05d5\u05e8 = closed — exclude
    "\u05e4\u05e2\u05d9\u05dc": None,  # \u05e4\u05e2\u05d9\u05dc = active/unknown — exclude
    "": None,
}

# Freshness threshold: GIS refreshes ~every 2 min; beyond this we flag as stale
STALE_THRESHOLD_SECONDS = 600  # 10 min


def parse_uniqueid(uid: str | None) -> datetime | None:
    """Parse 'DD/MM/YYYY HH:MM:SS' (Jerusalem local) to a UTC-aware datetime.

    Uses ZoneInfo("Asia/Jerusalem") for correct DST handling.
    Returns None when uid is absent or malformed.
    """
    if not uid:
        return None
    try:
        dt = datetime.strptime(uid, "%d/%m/%Y %H:%M:%S")
        return dt.replace(tzinfo=JERUSALEM)
    except ValueError:
        return None


def availability_from_attributes(attrs: dict) -> bool | None:
    """Return True (available), False (unavailable), or None (exclude).

    None means the lot's status cannot be used for prediction and must be
    excluded from training rows and inference.  Never return a numeric
    occupancy figure — these are categorical labels, not measurements.
    """
    return STATUS_TO_AVAILABLE.get(attrs.get("status_chenyon", ""), None)


def freshness_seconds(attrs: dict, now: datetime) -> float | None:
    """Seconds elapsed since the GIS UniqueId timestamp.

    Returns None when UniqueId is absent or unparseable.
    """
    ts = parse_uniqueid(attrs.get("UniqueId"))
    if ts is None:
        return None
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return (now - ts).total_seconds()


def is_stale(attrs: dict, now: datetime) -> bool:
    """True when the GIS reading is older than STALE_THRESHOLD_SECONDS or absent."""
    age = freshness_seconds(attrs, now)
    return age is None or age > STALE_THRESHOLD_SECONDS


def cyclic_hour(hour: int) -> tuple[float, float]:
    """Return (sin, cos) cyclic encoding of hour 0–23."""
    rad = hour * pi / 12
    return sin(rad), cos(rad)


def build_feature_vector(
    attrs: dict,
    weekday: int,
    holiday: float,
    event_pressure: float,
    neighbor_pressure: float,
    lot_zone: str,
    now: datetime,
) -> dict[str, float] | None:
    """Return a named feature dict for scikit-learn, or None on stale/unknown data.

    The 'available' key carries the binary label (1.0=available, 0.0=unavailable).
    It is derived from a categorical GIS status field — not a measured occupancy
    percentage.  Callers must NOT use this as a continuous occupancy estimate.

    None means the lot should be excluded; cold-start callers fall back to the
    last-known or seasonal-mean availability.
    """
    if is_stale(attrs, now):
        return None
    available = availability_from_attributes(attrs)
    if available is None:
        return None

    hour = now.hour
    hour_sin, hour_cos = cyclic_hour(hour)
    return {
        "hour_sin": hour_sin,
        "hour_cos": hour_cos,
        "hour": float(hour),
        "weekday": float(weekday),
        "nightlife": float(lot_zone == "nightlife"),
        "office": float(lot_zone == "office"),
        "culture": float(lot_zone == "culture"),
        "holiday": float(holiday),
        "event": float(event_pressure),
        "closure": 0.0,
        "neighbor_pressure": float(neighbor_pressure),
        # Binary availability label (heuristic from categorical status, not measured)
        "available": 1.0 if available else 0.0,
    }


def is_future_observation(observed_at: datetime, now: datetime | None = None) -> bool:
    """True when observed_at is in the future relative to now (M3: reject future timestamps)."""
    if now is None:
        now = datetime.now(UTC)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return observed_at > now
