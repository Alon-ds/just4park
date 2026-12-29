"""Feature engineering: GIS status → binary availability label, with freshness tracking."""

from datetime import UTC, datetime
from math import cos, pi, sin
from zoneinfo import ZoneInfo

JERUSALEM = ZoneInfo("Asia/Jerusalem")

# Hebrew status_chenyon → binary availability (True=available, False=unavailable, None=exclude).
# These are categorical labels from the GIS vendor, NOT measured occupancy percentages.
# A lot with status=None must be excluded from both training and inference.
STATUS_TO_AVAILABLE: dict[str, bool | None] = {
    "\u05e4\u05e0\u05d5\u05d9": True,  # vacant
    "\u05de\u05e2\u05d8": True,  # limited but available
    "\u05de\u05dc\u05d0": False,  # full
    "\u05e1\u05d2\u05d5\u05e8": None,  # closed — exclude
    "\u05e4\u05e2\u05d9\u05dc": None,  # active/unknown — exclude
    "": None,
}

# Freshness threshold: GIS refreshes ~every 2 min; beyond this we flag as stale
STALE_THRESHOLD_SECONDS = 600  # 10 min


def parse_uniqueid(uid: str | None) -> datetime | None:
    """Convert a GIS timestamp text like "27/12/2026 14:30:00" (Jerusalem time) into a datetime with
    the Jerusalem timezone.

    Using the real timezone means summer/winter time is handled correctly. Returns None if the text
    is missing or in the wrong format.
    """
    if not uid:
        return None
    try:
        dt = datetime.strptime(uid, "%d/%m/%Y %H:%M:%S")
        return dt.replace(tzinfo=JERUSALEM)
    except ValueError:
        return None


def availability_from_attributes(attrs: dict) -> bool | None:
    """Turn the Hebrew GIS status into True (available), False (full) or None (do not use).

    "Vacant" and "few spaces" mean True, "full" means False. "Closed" and "active" mean None. None
    means the lot cannot be used for training or forecasting. These are labels, not a measured
    occupancy number.
    """
    return STATUS_TO_AVAILABLE.get(attrs.get("status_chenyon", ""), None)


def freshness_seconds(attrs: dict, now: datetime) -> float | None:
    """Return how many seconds old the GIS reading is, measured from its UniqueId timestamp.

    Returns None if the UniqueId is missing or cannot be parsed.
    """
    ts = parse_uniqueid(attrs.get("UniqueId"))
    if ts is None:
        return None
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return (now - ts).total_seconds()


def is_stale(attrs: dict, now: datetime) -> bool:
    """Return True if the GIS reading is too old (more than 10 minutes, STALE_THRESHOLD_SECONDS) or has
    no valid timestamp.
    """
    age = freshness_seconds(attrs, now)
    return age is None or age > STALE_THRESHOLD_SECONDS


def cyclic_hour(hour: int) -> tuple[float, float]:
    """Turn an hour (0-23) into a (sin, cos) pair.

    This lets a model understand that 23:00 and 00:00 are close to each other, which a plain number
    (23 vs 0) does not show.
    """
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
    closure_active: bool | None = None,
) -> dict[str, float | None] | None:
    """Build the named inputs (features) for one lot, for a scikit-learn model.

    Returns None if the reading is too old or its status cannot be used; the lot should then be
    skipped. Otherwise it returns hour (plain and sin/cos), weekday, lot zone flags (nightlife,
    office, culture), holiday, event and neighbour pressure, closure, and the label `available` (1.0
    or 0.0).

    `available` comes from the categorical status, so do not treat it as a measured occupancy
    percentage.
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
        "closure": None if closure_active is None else float(closure_active),
        "neighbor_pressure": float(neighbor_pressure),
        # Binary availability label (heuristic from categorical status, not measured)
        "available": 1.0 if available else 0.0,
    }


def is_future_observation(observed_at: datetime, now: datetime | None = None) -> bool:
    """Return True if `observed_at` is later than now (such a timestamp must be rejected).

    If `now` is not given, the current time is used. A time without timezone is treated as UTC.
    """
    if now is None:
        now = datetime.now(UTC)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return observed_at > now
