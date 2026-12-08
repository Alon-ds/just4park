"""Evidence-backed operator tariffs for Tel Aviv public parking lots."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from services.public_lots_service.services.pricing import CapPolicy, Tariff

LOCAL_TZ = ZoneInfo("Asia/Jerusalem")


@dataclass(frozen=True)
class TariffRules:
    billing_unit_minutes: int
    hourly_rate_agorot: int
    daily_max_agorot: int | None = None
    cap_policy: CapPolicy | None = None
    night_rate_agorot: int | None = None
    shabbat_rate_agorot: int | None = None
    free_first_minutes: int = 0

    def __post_init__(self) -> None:
        if self.billing_unit_minutes <= 0:
            raise ValueError("billing_unit_minutes must be positive")
        if self.hourly_rate_agorot < 0:
            raise ValueError("hourly_rate_agorot must be non-negative")


@dataclass(frozen=True)
class RegistryEntry:
    lot_id: str
    operator: str
    source_description: str
    source_url: str
    effective_from: date
    effective_until: date
    rules: TariffRules

    def __post_init__(self) -> None:
        if not all(
            value.strip() for value in (self.lot_id, self.operator, self.source_description)
        ):
            raise ValueError("lot identity, operator, and source description are required")
        url = urlsplit(self.source_url)
        if url.scheme != "https" or not url.hostname:
            raise ValueError("source URL must be an HTTPS evidence link")
        if self.effective_until < self.effective_from:
            raise ValueError("tariff expiry must be on or after its effective date")


# Register a lot only after reviewing the GIS identity and official operator evidence.
# The previous descriptive placeholders have no verified identity or source URL.
_INDEX: dict[str, list[RegistryEntry]] = {}


def lookup(lot_id: str, *, as_of: date | None = None) -> RegistryEntry | None:
    day = as_of or datetime.now(LOCAL_TZ).date()
    applicable = sorted(
        (
            entry
            for entry in _INDEX.get(lot_id, ())
            if entry.effective_from <= day <= entry.effective_until
        ),
        key=lambda entry: entry.effective_from,
    )
    return applicable[-1] if applicable else None


def is_verified(lot_id: str, *, as_of: date | None = None) -> bool:
    return lookup(lot_id, as_of=as_of) is not None


def stay_dates(arrival_at: datetime, exit_at: datetime) -> tuple[date, date]:
    """Return the first and last local days touched by the half-open stay."""
    first = arrival_at.astimezone(LOCAL_TZ).date()
    last = (exit_at.astimezone(UTC) - timedelta(microseconds=1)).astimezone(LOCAL_TZ).date()
    return first, last


def resolve_tariff(
    lot_id: str, arrival_at: datetime, exit_at: datetime
) -> tuple[Tariff, RegistryEntry | None]:
    first, last = stay_dates(arrival_at, exit_at)
    entry = lookup(lot_id, as_of=first)
    if (
        entry is None
        or last > entry.effective_until
        or any(first < other.effective_from <= last for other in _INDEX.get(lot_id, ()))
    ):
        return Tariff(hourly_agorot=None), None

    rules = entry.rules
    supported = (
        rules.night_rate_agorot is None
        and rules.shabbat_rate_agorot is None
        and rules.free_first_minutes == 0
    )
    return Tariff(
        hourly_agorot=rules.hourly_rate_agorot,
        daily_max_agorot=rules.daily_max_agorot,
        cap_policy=rules.cap_policy,
        verified=supported,
        source=entry.source_url,
        currency="ILS",
        billing_unit="hour",
        billing_increment_minutes=rules.billing_unit_minutes,
    ), entry
