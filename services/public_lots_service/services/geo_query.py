"""PostgreSQL great-circle distance expression for parking-lot radius searches."""

from sqlalchemy import func
from sqlalchemy.sql.elements import ColumnElement

from services.shared.geo import EARTH_RADIUS_M
from services.shared.models import PublicLot


def distance_m(lat: float, lon: float) -> ColumnElement[float]:
    """Build a database expression that gives the distance in metres between a point (lat, lon) and
    each lot's position.

    It uses the haversine formula (straight line over the Earth's surface). A small clamp avoids
    rounding errors near the poles. Used to find lots inside a search radius and to sort them by
    distance.
    """
    lat_delta = func.radians(PublicLot.lat - lat)
    lon_delta = func.radians(PublicLot.lon - lon)
    half_lat = func.sin(lat_delta / 2)
    half_lon = func.sin(lon_delta / 2)
    cos_product = func.cos(func.radians(lat)) * func.cos(func.radians(PublicLot.lat))
    a = half_lat * half_lat + cos_product * half_lon * half_lon
    return 2 * EARTH_RADIUS_M * func.asin(func.sqrt(func.least(1.0, func.greatest(0.0, a))))
