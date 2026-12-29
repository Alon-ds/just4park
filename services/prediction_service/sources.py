"""Candidate source registry; registration does not imply verified availability."""

from dataclasses import dataclass

GIS_ROOT = "https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer"


@dataclass(frozen=True)
class Source:
    """A candidate data source: its key, URL, category, how often to poll it (in seconds), and whether
    it is enabled (off by default).
    """

    key: str
    url: str
    category: str
    interval_seconds: int
    enabled: bool = False


GIS_LAYERS = (
    (970, "occupancy", 120),
    (556, "licensed_lots", 86400),
    (555, "commercial_lot_candidates", 86400),
    (488, "ahuzot_hahof_lots", 86400),
    (476, "permit_zones", 86400),
    (410, "events", 21600),
    (745, "venues", 86400),
    (579, "beaches", 604800),
    (479, "roadworks", 900),
    (636, "traffic_directions", 86400),
    (925, "businesses", 604800),
)

SOURCES = tuple(
    Source(f"tlv_{layer}", f"{GIS_ROOT}/{layer}/query", category, interval)
    for layer, category, interval in GIS_LAYERS
) + (
    Source("hebcal", "https://www.hebcal.com/hebcal", "calendar", 86400),
    Source("habima", "https://www.habima.co.il/", "event_discovery", 21600),
    Source("cameri", "https://www.cameri.co.il/", "event_discovery", 21600),
    Source("hatarbut", "https://www.hatarbut.co.il/", "event_discovery", 21600),
    Source("data_gov_il", "https://data.gov.il/", "catalog_discovery", 86400),
)
