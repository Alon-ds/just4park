from typing import Literal

from pydantic import BaseModel


class RankedOption(BaseModel):
    """The inputs of the v1 ranking for one lot: availability, normalized price and distance, and
    how well it fits the user's preference.
    """

    availability: float
    price_norm: float
    distance_norm: float
    preference_fit: float
    freshness_minutes: float = 0.0
    distance_m: float = 0.0
    lot_id: str = ""
    kind: Literal["public_lot", "private_listing"] = "public_lot"
