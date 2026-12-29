"""Verified enrichment of municipal events: GIS DigiTel layer 410 + official address layer 527.

Evidence model (nothing is guessed):
  * Start time: layer 410 `startdate` (epoch ms instant), shown in Asia/Jerusalem. Rejected when it is
    the 1899 sentinel or exactly local midnight (date-only), or already in the past (stale).
  * Coordinates: the event `location` text must exactly match an official address in layer 527
    (municipal address registry) AND the layer-410 point must lie within MAX_GEOMETRY_DISAGREEMENT_M of
    that official point. The official address point is then used. No neighborhood centroids, no
    fuzzy matching, no title parsing.
  * Identity: ListID+ItemID from the event page URL (same key as the CSV feed).
  * End time and attendance: no verified source -> left blank.
`prediction_eligible` is False unless every gate passes.
"""

from __future__ import annotations

import csv
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

GIS_BASE = "https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer"
EVENTS_LAYER_URL = f"{GIS_BASE}/410"
ADDRESS_LAYER_URL = f"{GIS_BASE}/527"
TEL_AVIV = ZoneInfo("Asia/Jerusalem")
NOTICE_TYPE = "הודעות בתוקף"  # "notices in force": municipal announcements, not events
MAX_GEOMETRY_DISAGREEMENT_M = 100.0
MAX_ADDRESS_AMBIGUITY_M = 100.0
MAX_LAYER_AGE = timedelta(hours=72)
REGISTRY_TTL = timedelta(days=7)
CANCEL_WORDS = ("נדחה", "נדחתה", "בוטל", "מבוטל", "מבוטלת", "ביטול", "cancel", "postpone")
SENTINEL_BEFORE = datetime(2000, 1, 1, tzinfo=UTC)

MIN_VENUE_CAPACITY = 600  # only events at venues holding at least this many people are relevant
LARGE_VENUES_PATH = Path(__file__).parent / "reference" / "large_venues.csv"

JsonFetch = Callable[[str, dict[str, str]], dict]


def http_json(url: str, params: dict[str, str], *, timeout: float = 90.0, retries: int = 3) -> dict:
    """GET an ArcGIS REST JSON endpoint with timeout and exponential backoff."""
    query = urllib.parse.urlencode({**params, "f": "json"})
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                f"{url}?{query}", headers={"User-Agent": "just4park-events/1.0"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                data = json.load(resp)
            if "error" in data:
                raise ConnectionError(str(data["error"]))
            return data
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, ConnectionError) as exc:
            last = exc
            time.sleep(2**attempt)
    raise ConnectionError(f"GIS endpoint unavailable: {url}: {last}")


def fetch_all(url: str, params: dict[str, str], fetch: JsonFetch = http_json) -> list[dict]:
    """Page through a layer query (resultOffset) until exhausted."""
    out: list[dict] = []
    offset = 0
    while True:
        page = fetch(
            f"{url}/query", {**params, "resultOffset": str(offset), "resultRecordCount": "1000"}
        )
        features = page.get("features", [])
        out.extend(features)
        if not features or not page.get("exceededTransferLimit", len(features) >= 1000):
            return out
        offset += len(features)


def fetch_gis_events(fetch: JsonFetch = http_json) -> list[dict]:
    return fetch_all(
        f"{EVENTS_LAYER_URL}",
        {
            "where": "1=1",
            "outFields": "*",
            "outSR": "4326",
            "orderByFields": "OBJECTID",
        },
        fetch,
    )


def normalize_address(text: str | None) -> str:
    """Whitespace/quote normalisation only (no fuzzy matching)."""
    return re.sub(r"\s+", " ", re.sub(r"[\"'״׳]", "", text or "")).strip()


def distance_m(lat: float, lon: float, lat2: float, lon2: float) -> float:
    return math.hypot((lat - lat2) * 111_320, (lon - lon2) * 111_320 * math.cos(math.radians(lat)))


REGISTRY_COLUMNS = ("address_id", "address", "latitude", "longitude", "source_imported_at")


def load_address_registry(
    directory: Path, now: datetime, fetch: JsonFetch = http_json
) -> dict[str, list[tuple[float, float, str]]]:
    """Official address points keyed by normalised full address. Cached 7 days on disk."""
    path = directory / "address_registry.csv"
    if not path.exists() or now - datetime.fromtimestamp(path.stat().st_mtime, UTC) > REGISTRY_TTL:
        try:
            features = fetch_all(
                ADDRESS_LAYER_URL,
                {
                    "where": "1=1",
                    "outFields": "id_ktovet,t_ktovet_melea,lat,lon,date_import",
                    "returnGeometry": "false",
                    "orderByFields": "oid_ktovet",
                },
                fetch,
            )
            rows = [
                f["attributes"]
                for f in features
                if f["attributes"].get("lat") is not None and f["attributes"].get("lon") is not None
            ]
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(REGISTRY_COLUMNS)
                for a in rows:
                    writer.writerow(
                        [
                            a["id_ktovet"],
                            normalize_address(a["t_ktovet_melea"]),
                            a["lat"],
                            a["lon"],
                            a.get("date_import", ""),
                        ]
                    )
            tmp.replace(path)
        except ConnectionError:
            if not path.exists():
                raise
    registry: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    with path.open(encoding="utf-8", newline="") as handle:
        for r in csv.DictReader(handle):
            registry[r["address"]].append(
                (float(r["latitude"]), float(r["longitude"]), r["address_id"])
            )
    return registry


def load_large_venues(path: Path = LARGE_VENUES_PATH) -> dict[str, int]:
    """Owner-approved large venues: normalised official address -> capacity.

    Only rows with status=approved, a numeric capacity >= MIN_VENUE_CAPACITY and a source_url count.
    Capacity is the hall's capacity, not an attendance figure.
    """
    if not path.exists():
        return {}
    venues: dict[str, int] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for r in csv.DictReader(handle):
            cap = (r.get("capacity") or "").strip()
            if (
                r.get("status", "").strip() == "approved"
                and cap.isdigit()
                and int(cap) >= MIN_VENUE_CAPACITY
                and (r.get("source_url") or "").strip()
            ):
                venues[normalize_address(r["address"])] = int(cap)
    return venues


def _local_start(epoch_ms: int | None) -> datetime | None:
    if epoch_ms is None:
        return None
    instant = datetime.fromtimestamp(epoch_ms / 1000, UTC)
    return None if instant < SENTINEL_BEFORE else instant.astimezone(TEL_AVIV)


def evaluate_feature(
    feature: dict,
    registry: dict[str, list[tuple[float, float, str]]],
    *,
    now: datetime,
    layer_stale: bool,
    key: str,
    csv_row: dict[str, str] | None,
    duplicate_conflict: bool,
    large_venues: dict[str, int] | None = None,
) -> dict[str, str]:
    """Apply every validation gate to one layer-410 feature. Returns enrichment columns."""
    a = feature["attributes"]
    geom = feature.get("geometry") or {}
    reasons: list[str] = []
    out = {
        "event_start": "",
        "venue_latitude": "",
        "venue_longitude": "",
        "cancelled": "false",
        "start_evidence": "",
        "location_text": a.get("location") or "",
        "location_verification": "",
    }
    if key.startswith("tlv-h-") or key.endswith("-0"):
        reasons.append("missing_event_identity")
    if duplicate_conflict:
        reasons.append("contradictory_duplicate_records")
    if layer_stale:
        reasons.append("gis_layer_stale")
    text = f"{a.get('title') or ''} {a.get('summary') or ''}".lower()
    if any(word in text for word in CANCEL_WORDS):
        out["cancelled"] = "true"
        reasons.append("cancelled_or_postponed")

    start = _local_start(a.get("startdate"))
    if start is None:
        reasons.append("start_missing_sentinel")
    elif (start.hour, start.minute, start.second) == (0, 0, 0):
        reasons.append("start_date_only")
    elif start.astimezone(UTC) < now:
        reasons.append("stale_start_in_past")
    else:
        out["event_start"] = start.isoformat()
        out["start_evidence"] = (
            f"GIS layer 410 startdate={a['startdate']}ms -> {start.isoformat()} Asia/Jerusalem"
        )
    if csv_row and start is not None and csv_row.get("event_date"):
        if csv_row["event_date"] != start.date().isoformat():
            reasons.append("contradicts_csv_date")

    loc = normalize_address(a.get("location"))
    candidates = registry.get(loc, [])
    if not loc:
        reasons.append("no_location_text")
    elif not candidates:
        reasons.append("location_unverified_no_official_address_match")
    elif not geom or "x" not in geom:
        reasons.append("no_geometry")
    else:
        spread = max(
            (distance_m(c[0], c[1], d[0], d[1]) for c in candidates for d in candidates), default=0
        )
        best = min(candidates, key=lambda c: distance_m(geom["y"], geom["x"], c[0], c[1]))
        gap = distance_m(geom["y"], geom["x"], best[0], best[1])
        if spread > MAX_ADDRESS_AMBIGUITY_M:
            reasons.append("ambiguous_address")
        elif gap > MAX_GEOMETRY_DISAGREEMENT_M:
            reasons.append(f"geometry_disagrees_with_official_address_{gap:.0f}m")
        elif not (31.9 <= best[0] <= 32.3 and 34.6 <= best[1] <= 35.0):
            reasons.append("coordinates_out_of_bounds")
        else:
            out["venue_latitude"] = f"{best[0]:.6f}"
            out["venue_longitude"] = f"{best[1]:.6f}"
            out["location_verification"] = (
                f"official address layer 527 id={best[2]} exact match '{loc}'; "
                f"layer-410 point differs {gap:.1f} m"
            )
    capacity = (large_venues or {}).get(loc)
    if capacity is None:
        reasons.append("not_relevant_venue_below_large_event_threshold")
    else:
        out["venue_capacity"] = str(capacity)
    out["rejection_reasons"] = ";".join(reasons)
    out["prediction_eligible"] = "true" if not reasons else "false"
    return out


def enrich_rows(
    rows: dict[str, dict[str, str]],
    features: list[dict],
    registry: dict[str, list[tuple[float, float, str]]],
    *,
    now: datetime,
    key_for_url: Callable[[str, str], str],
    new_row: Callable[[], dict[str, str]],
    large_venues: dict[str, int] | None = None,
) -> dict[str, int]:
    """Merge layer-410 evidence into candidate rows (mutates `rows`). Returns coverage stats."""
    stats = {"gis_features": len(features), "gis_notices_excluded": 0, "gis_events": 0}
    imported = [
        f["attributes"].get("dateImport") for f in features if f["attributes"].get("dateImport")
    ]
    newest = datetime.fromtimestamp(max(imported) / 1000, UTC) if imported else None
    layer_stale = newest is None or now - newest > MAX_LAYER_AGE
    stamp = now.astimezone(UTC).isoformat()
    keyed: dict[str, list[dict]] = defaultdict(list)
    for f in features:
        a = f["attributes"]
        if a.get("type") == NOTICE_TYPE:
            stats["gis_notices_excluded"] += 1
            continue
        keyed[
            key_for_url(
                a.get("sitemapurl") or "",
                f"{a.get('title')}|{a.get('location')}|{a.get('startdate')}",
            )
        ].append(f)
    for key, group in keyed.items():
        stats["gis_events"] += 1
        signatures = {
            (
                g["attributes"].get("startdate"),
                round(g["geometry"]["x"], 5),
                round(g["geometry"]["y"], 5),
            )
            for g in group
            if g.get("geometry")
        }
        feature = group[0]
        a = feature["attributes"]
        base = rows.get(key)
        enrichment = evaluate_feature(
            feature,
            registry,
            now=now,
            layer_stale=layer_stale,
            key=key,
            csv_row=base,
            duplicate_conflict=len(signatures) > 1,
            large_venues=large_venues,
        )
        start = _local_start(a.get("startdate"))
        row = base if base is not None else new_row()
        row.update(
            event_key=key,
            event_name=(a.get("title") or "").strip(),
            schedule_retrieved_at=stamp,
            source_url=a.get("sitemapurl") or "",
            event_date=(start.date().isoformat() if start else row.get("event_date", "")),
            gis_object_id=str(a.get("OBJECTID", "")),
            gis_type=a.get("type") or "",
            **enrichment,
        )
        if base and base.get("cancelled") == "true":
            row["cancelled"] = "true"
            if "cancelled_or_postponed" not in row["rejection_reasons"]:
                row["rejection_reasons"] = ";".join(
                    filter(None, [row["rejection_reasons"], "cancelled_or_postponed"])
                )
            row["prediction_eligible"] = "false"
        rows[key] = row
    return stats
