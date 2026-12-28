import logging
import math
from dataclasses import dataclass
from typing import Any

import httpx

from services.shared.config import settings
from services.shared.models import LotStatus

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10.0
QUERY_PARAMS = {"where": "1=1", "outFields": "*", "f": "json", "outSR": "4326"}

# Attribute names of Tel Aviv GIS layer 970.
FIELD_MAP = {
    "lot_id": "code_achoza",
    "name": "shem_chenyon",
    "status": "status_chenyon",
    "address": "ktovet",
    "observed_at": "tr_status_chenyon",
    "capacity": "mispar_mekomot_bchenyon",
    "tariff_day": "taarif_yom",
    "tariff_day_window": "chalon_taarif_yom",
    "tariff_night": "taarif_layla",
    "tariff_night_window": "chalon_zman_taarif_layla",
    "tariff_daily": "taarif_yomi",
    "tariff_daily_window": "chalon_zman_taarif_yomi",
    "tariff_monthly_day": "taarif_yom_manuy_chodshi",
    "tariff_monthly_day_window": "chalon_zman_yom_taarif_yomi",
    "tariff_monthly_night": "taarif_layla_manuy_chodshi",
    "tariff_monthly_night_window": "chalon_zman_layal_taarif_yomi",
    "tariff_notes": "hearot_taarif",
    "opening_hours": "chalon_zman_chenyon_patoach",
    "source_imported_at": "date_import",
}

# Source availability labels to LotStatus. Unknown labels map to UNKNOWN.
STATUS_MAP = {
    "\u05e4\u05e0\u05d5\u05d9": LotStatus.AVAILABLE,
    "\u05de\u05e2\u05d8": LotStatus.LIMITED,
    "\u05de\u05e2\u05d8 \u05de\u05e7\u05d5\u05de\u05d5\u05ea": LotStatus.LIMITED,
    "\u05de\u05dc\u05d0": LotStatus.FULL,
    "\u05e1\u05d2\u05d5\u05e8": LotStatus.CLOSED,
}


@dataclass
class GISLotRaw:
    """A parking lot as read from the municipal GIS layer: id, name, position, status, tariffs and
    opening hours as published, address, capacity, and the observation time.
    """

    lot_id: str
    name: str
    lat: float
    lon: float
    status: LotStatus
    tariff_day: float | None = None
    tariff_night: float | None = None
    address: str | None = None
    observed_at: int | None = None
    capacity: int | None = None
    tariff_daily: float | None = None
    tariff_notes: str | None = None
    opening_hours: str | None = None
    tariff_day_text: str | None = None
    tariff_day_window: str | None = None
    tariff_night_text: str | None = None
    tariff_night_window: str | None = None
    tariff_daily_text: str | None = None
    tariff_daily_window: str | None = None
    tariff_monthly_day_text: str | None = None
    tariff_monthly_day_window: str | None = None
    tariff_monthly_night_text: str | None = None
    tariff_monthly_night_window: str | None = None
    source_imported_at: str | None = None


def _to_float(value: Any) -> float | None:
    """Convert a value to a finite float, or None when it is not a valid number (booleans are
    rejected).
    """
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _to_capacity(value: Any) -> int | None:
    """Accept nonnegative whole numbers that fit the database integer column."""
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    if isinstance(value, float) and not value.is_integer():
        return None
    try:
        capacity = int(value)
    except (ValueError, OverflowError):
        return None
    return capacity if 0 <= capacity <= 2_147_483_647 else None


def _to_text(value: Any) -> str | None:
    """Preserve provider wording and represent numeric values, including zero, as text."""
    if isinstance(value, str):
        return value or None
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return str(value)
    return None


def _parse_feature(feature: dict[str, Any]) -> GISLotRaw | None:
    """Convert one GIS feature to a GISLotRaw. Returns None when the id or position is missing; an
    unknown status becomes UNKNOWN.
    """
    attrs = feature.get("attributes") or {}
    geom = feature.get("geometry") or {}
    lot_id = attrs.get(FIELD_MAP["lot_id"])
    lon, lat = _to_float(geom.get("x")), _to_float(geom.get("y"))
    if lot_id is None or lat is None or lon is None:
        return None
    raw_status = attrs.get(FIELD_MAP["status"])
    return GISLotRaw(
        lot_id=str(lot_id),
        name=str(attrs.get(FIELD_MAP["name"]) or f"Lot {lot_id}"),
        lat=lat,
        lon=lon,
        status=STATUS_MAP.get(str(raw_status).strip(), LotStatus.UNKNOWN),
        address=_to_text(attrs.get(FIELD_MAP["address"])),
        observed_at=attrs.get(FIELD_MAP["observed_at"]),
        capacity=_to_capacity(attrs.get(FIELD_MAP["capacity"])),
        tariff_day=_to_float(attrs.get(FIELD_MAP["tariff_day"])),
        tariff_night=_to_float(attrs.get(FIELD_MAP["tariff_night"])),
        tariff_daily=_to_float(attrs.get(FIELD_MAP["tariff_daily"])),
        tariff_notes=_to_text(attrs.get(FIELD_MAP["tariff_notes"])),
        opening_hours=_to_text(attrs.get(FIELD_MAP["opening_hours"])),
        tariff_day_text=_to_text(attrs.get(FIELD_MAP["tariff_day"])),
        tariff_day_window=_to_text(attrs.get(FIELD_MAP["tariff_day_window"])),
        tariff_night_text=_to_text(attrs.get(FIELD_MAP["tariff_night"])),
        tariff_night_window=_to_text(attrs.get(FIELD_MAP["tariff_night_window"])),
        tariff_daily_text=_to_text(attrs.get(FIELD_MAP["tariff_daily"])),
        tariff_daily_window=_to_text(attrs.get(FIELD_MAP["tariff_daily_window"])),
        tariff_monthly_day_text=_to_text(attrs.get(FIELD_MAP["tariff_monthly_day"])),
        tariff_monthly_day_window=_to_text(attrs.get(FIELD_MAP["tariff_monthly_day_window"])),
        tariff_monthly_night_text=_to_text(attrs.get(FIELD_MAP["tariff_monthly_night"])),
        tariff_monthly_night_window=_to_text(attrs.get(FIELD_MAP["tariff_monthly_night_window"])),
        source_imported_at=_to_text(attrs.get(FIELD_MAP["source_imported_at"])),
    )


async def fetch_layer_970(client: httpx.AsyncClient | None = None) -> list[GISLotRaw]:
    """Fetch parking lots from the Tel Aviv GIS; any failure degrades to an empty list."""
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=TIMEOUT_SECONDS)
    try:
        resp = await http.get(settings.GIS_LAYER_970_URL, params=QUERY_PARAMS)
        resp.raise_for_status()
        features = resp.json()["features"]
        lots = [lot for f in features if (lot := _parse_feature(f)) is not None]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        logger.warning("GIS layer 970 fetch failed: %s", exc)
        return []
    finally:
        if owns_client:
            await http.aclose()
    return lots
