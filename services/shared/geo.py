import math

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in metres between two latitude and longitude points on the Earth (haversine
    formula).
    """
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dlmb = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def bounding_box(lat: float, lon: float, radius_m: float) -> tuple[float, float, float, float]:
    """Return (min_lat, max_lat, min_lon, max_lon) for a circle on the globe."""
    dlat = radius_m / EARTH_RADIUS_M * (180.0 / math.pi)
    dlon = dlat / max(math.cos(math.radians(lat)), 1e-10)
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon
