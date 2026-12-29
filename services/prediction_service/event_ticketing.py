"""Large-venue events from the Kupat Tel Aviv ticketing system's public JSON API.

Endpoints (no key; robots.txt allows crawling; polled at most every few hours):
  https://tickets.kupat.co.il/api/venues         venue id, name, capacity
  https://tickets.kupat.co.il/api/presentations  every on-sale performance, tz-aware start, duration

Evidence rules (same reliability gate as the municipal feed):
  * start: `dateTimeFormatted` (ISO with offset). Date-only/00:00 starts are rejected.
  * end: start + `durationInMinutes` as listed by the ticketing system (labelled as such).
  * relevance: the venue's `capacity` in the ticketing system must be >= MIN_VENUE_CAPACITY.
    Capacity 0 means unknown -> rejected. Capacity is NOT attendance; attendance stays blank.
  * coordinates: the venue's own map-link destination point, accepted only if it lies within
    MAX_ADDRESS_DISTANCE_M of an official municipal address point (layer 527); or an owner-approved
    row in reference/venue_coordinates.csv (also bounds-checked). Otherwise rejected.
"""

from __future__ import annotations

import csv
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

from services.prediction_service.event_enrich import (
    CANCEL_WORDS,
    MIN_VENUE_CAPACITY,
    TEL_AVIV,
    distance_m,
)

API_BASE = "https://tickets.kupat.co.il/api"
MAX_ADDRESS_DISTANCE_M = 50.0
VENUE_COORDS_PATH = Path(__file__).parent / "reference" / "venue_coordinates.csv"
CITY_WORDS = ("תל אביב", "יפו")
KEY_PREFIX = "kupat-"


def http_get_json(path: str, *, timeout: float = 60.0, retries: int = 3):
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                f"{API_BASE}/{path}", headers={"User-Agent": "just4park-events/1.0"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last = exc
            time.sleep(2**attempt)
    raise ConnectionError(f"ticketing API unavailable: {path}: {last}")


def fetch_ticketing(fetch=http_get_json) -> tuple[dict[int, dict], list[dict]]:
    venues = {int(v["venueId"]): v for v in fetch("venues")}
    return venues, list(fetch("presentations")["presentations"])


def _map_point(url: str | None) -> tuple[float, float] | None:
    m = re.search(r"!2m2!1d([\d.]+)!2d([\d.]+)", urllib.parse.unquote(url or ""))
    return (float(m.group(2)), float(m.group(1))) if m else None


def load_venue_coordinates(path: Path = VENUE_COORDS_PATH) -> dict[int, tuple[float, float, str]]:
    out: dict[int, tuple[float, float, str]] = {}
    if path.exists():
        with path.open(encoding="utf-8", newline="") as handle:
            for r in csv.DictReader(handle):
                if r.get("status") == "approved" and r.get("source_url"):
                    out[int(r["venue_id"])] = (
                        float(r["latitude"]),
                        float(r["longitude"]),
                        r["source_url"],
                    )
    return out


def _nearest(points, lat: float, lon: float):
    best = min(points, key=lambda a: distance_m(lat, lon, a[0], a[1]))
    return best, distance_m(lat, lon, best[0], best[1])


def evaluate_presentation(p, venue, points, manual, *, now: datetime) -> dict[str, str]:
    reasons: list[str] = []
    out = {
        "event_start": "",
        "event_end": "",
        "venue_latitude": "",
        "venue_longitude": "",
        "cancelled": "false",
        "start_evidence": "",
        "location_verification": "",
        "venue_capacity": "",
    }
    if p.get("private"):
        reasons.append("private_event")
    text = f"{p.get('featureName') or ''} {p.get('specialMessage') or ''}".lower()
    if any(w in text for w in CANCEL_WORDS):
        out["cancelled"] = "true"
        reasons.append("cancelled_or_postponed")
    try:
        start = datetime.fromisoformat(p["dateTimeFormatted"]).astimezone(TEL_AVIV)
    except (KeyError, ValueError, TypeError):
        start = None
    if start is None:
        reasons.append("start_missing")
    elif (start.hour, start.minute) == (0, 0):
        reasons.append("start_date_only")
    elif start.astimezone(UTC) < now:
        reasons.append("stale_start_in_past")
    else:
        out["event_start"] = start.isoformat()
        duration = p.get("durationInMinutes") or 0
        if duration > 0:
            out["event_end"] = (start + timedelta(minutes=duration)).isoformat()
        out["start_evidence"] = (
            f"ticketing presentations/{p['id']} dateTimeFormatted={p['dateTimeFormatted']}; "
            f"end=start+durationInMinutes({duration}); doors {p.get('doorsOpenDateTime')}"
        )
    capacity = int((venue or {}).get("capacity") or 0)
    if capacity <= 0:
        reasons.append("venue_capacity_unknown")
    elif capacity < MIN_VENUE_CAPACITY:
        reasons.append("not_relevant_venue_below_large_event_threshold")
    else:
        out["venue_capacity"] = str(capacity)
    vid = int(p["venueId"])
    if vid in manual:
        lat, lon, src = manual[vid]
        if 31.9 <= lat <= 32.3 and 34.6 <= lon <= 35.0:
            out["venue_latitude"], out["venue_longitude"] = f"{lat:.6f}", f"{lon:.6f}"
            out["location_verification"] = f"owner-approved venue_coordinates.csv: {src}"
        else:
            reasons.append("coordinates_out_of_bounds")
    else:
        point = _map_point(p.get("locationMapsUrl")) or _map_point(
            (venue or {}).get("LocationDirectionLinkGoogle")
        )
        if point is None or not points:
            reasons.append("no_verified_venue_coordinates")
        else:
            near, gap = _nearest(points, *point)
            if gap > MAX_ADDRESS_DISTANCE_M:
                reasons.append(f"venue_point_not_at_official_address_{gap:.0f}m")
            else:
                out["venue_latitude"], out["venue_longitude"] = f"{near[0]:.6f}", f"{near[1]:.6f}"
                out["location_verification"] = (
                    f"venue map-link point is {gap:.1f} m from official address "
                    f"'{near[2]}' (layer 527); official point used"
                )
    out["rejection_reasons"] = ";".join(reasons)
    out["prediction_eligible"] = "true" if not reasons else "false"
    return out


def enrich_ticketing(
    rows, venues, presentations, registry, *, now: datetime, new_row
) -> dict[str, int]:
    """Add one candidate row per Tel Aviv-Yafo presentation (mutates `rows`)."""
    points = [(la, lo, addr) for addr, lst in registry.items() for la, lo, _ in lst]
    manual = load_venue_coordinates()
    stamp = now.astimezone(UTC).isoformat()
    stats = {"ticketing_presentations": len(presentations), "ticketing_in_tel_aviv": 0}
    for p in presentations:
        venue = venues.get(int(p["venueId"]))
        city = p.get("venueCity") or ""
        if not any(w in city for w in CITY_WORDS):
            continue
        stats["ticketing_in_tel_aviv"] += 1
        key = f"{KEY_PREFIX}{p['id']}"
        ev = evaluate_presentation(p, venue, points, manual, now=now)
        start = ev["event_start"][:10] or (p.get("businessDate") or "")
        row = new_row()
        row.update(
            event_key=key,
            event_name=f"{(p.get('featureName') or '').strip()} - {p.get('venueName') or ''}".strip(),
            schedule_retrieved_at=stamp,
            source_url=f"{API_BASE}/presentations#presentation-{p['id']}",
            event_date=start,
            gis_type="kupat_ticketing",
            location_text=p.get("venueName") or "",
            doors_open=p.get("doorsOpenDateTime") or "",
            duration_minutes=str(p.get("durationInMinutes") or ""),
            soldout=str(bool(p.get("soldout"))).lower(),
            category=p.get("featureCategoryName") or "",
            **ev,
        )
        rows[key] = row
    return stats
