from services.shared.models import LotStatus
from services.shared.schemas.search import RankedOption

# S = 0.35*A + 0.25*(1-P) + 0.25*(1-D) + 0.15*F
W_AVAILABILITY = 0.35
W_PRICE = 0.25
W_DISTANCE = 0.25
W_PREFERENCE = 0.15

# Base availability per status; multiplied by the reading's confidence.
STATUS_AVAILABILITY: dict[LotStatus, float] = {
    LotStatus.AVAILABLE: 0.9,
    LotStatus.LIMITED: 0.5,
    LotStatus.FULL: 0.05,
    LotStatus.CLOSED: 0.0,
    LotStatus.UNKNOWN: 0.3,
}

# No user preferences are modelled yet: neutral preference fit.
DEFAULT_PREFERENCE_FIT = 0.5


# A reading older than the staleness window counts for half as much.
STALE_CONFIDENCE_FACTOR = 0.5
# Lots with no published tariff are neither cheapest nor priciest.
NEUTRAL_PRICE_NORM = 0.5


def availability(status: LotStatus, confidence: float, is_stale: bool = False) -> float:
    """Score how available a lot looks, from 0 to 1.

    It is the base value of the status (AVAILABLE 0.9, LIMITED 0.5, UNKNOWN 0.3, FULL 0.05, CLOSED
    0) times the confidence of the reading. A stale reading counts only half as much.
    """
    if is_stale:
        confidence *= STALE_CONFIDENCE_FACTOR
    return STATUS_AVAILABILITY[status] * confidence


def price_norm(tariff: float | None, max_tariff: float) -> float:
    """Turn a price into a number from 0 (cheapest) to 1 (the most expensive candidate).

    If the price is unknown, return 0.5 so the lot is neither the cheapest nor the most expensive.
    """
    if tariff is None:
        return NEUTRAL_PRICE_NORM
    return tariff / max_tariff if max_tariff else 0.0


def score(option: RankedOption) -> float:
    """Give one option a score; higher is better.

    35% availability, 25% cheap price, 25% short distance and 15% match with the user's preference.
    """
    return (
        W_AVAILABILITY * option.availability
        + W_PRICE * (1 - option.price_norm)
        + W_DISTANCE * (1 - option.distance_norm)
        + W_PREFERENCE * option.preference_fit
    )


def rank(options: list[RankedOption]) -> list[RankedOption]:
    """Sort the options from best to worst.

    First by score (highest first). If the scores are equal: fresher data first, then the closer
    lot, then the lot id.
    """
    return sorted(
        options,
        key=lambda o: (-score(o), o.freshness_minutes, o.distance_m, o.lot_id),
    )
