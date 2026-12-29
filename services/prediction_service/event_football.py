"""Football matches at Bloomfield Stadium from TheSportsDB (free documented test key "123").

Reliability notes (verified against real responses):
  * `strTimestamp` is UTC and is the only time field used. `strTimeLocal` is WRONG (it applies +2 h
    in August and +3 h in December, the reverse of Israel's real offsets) and is ignored. After
    converting strTimestamp with Asia/Jerusalem, kickoffs land on 20:00 / 20:15 / 20:30, the
    standard Israeli league slots, which is the plausibility evidence for the conversion.
  * End time and attendance are not provided: left blank (no inference).
  * Venue must be exactly "Bloomfield Stadium" (idVenue 18008). Capacity comes from the venue
    record (>= MIN_VENUE_CAPACITY). Coordinates come from the owner-approved row for venue 93 in
    reference/venue_coordinates.csv (two sources agree).
  * Free key returns one league round per call and one "next" match per team, so only the next
    few rounds plus each club's next match (cups/Europe) are visible. Poll sparingly.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

from services.prediction_service.event_enrich import MIN_VENUE_CAPACITY, TEL_AVIV
from services.prediction_service.event_ticketing import load_venue_coordinates

BASE = "https://www.thesportsdb.com/api/v1/json"
LEAGUE_ID = "4644"  # Israeli Premier League
HOME_CLUBS = ("134315", "134124")  # Maccabi Tel Aviv, Hapoel Tel Aviv
BLOOMFIELD_TSDB_VENUE = "18008"
BLOOMFIELD_TICKETING_VENUE = 93
KEY_PREFIX = "fb-"
ROUNDS_AHEAD = 6
CALL_SPACING_S = 2.2  # free key: 30 requests/minute


def _key() -> str:
    return os.environ.get("THESPORTSDB_API_KEY", "123")


def http_get(path: str, *, timeout: float = 40.0, retries: int = 3):
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                f"{BASE}/{_key()}/{path}", headers={"User-Agent": "just4park-events/1.0"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last = exc
            time.sleep(2**attempt)
    raise ConnectionError(f"TheSportsDB unavailable: {path}: {last}")


def season_for(now: datetime) -> str:
    start = now.year if now.month >= 7 else now.year - 1
    return f"{start}-{start + 1}"


def fetch_fixtures(now: datetime, fetch=http_get, sleep=time.sleep) -> tuple[list[dict], dict]:
    """Return (events, venue). Raises ConnectionError if the first call fails."""
    season = season_for(now)
    venue = (fetch(f"lookupvenue.php?id={BLOOMFIELD_TSDB_VENUE}").get("venues") or [{}])[0]
    nxt = fetch(f"eventsnextleague.php?id={LEAGUE_ID}").get("events") or []
    sleep(CALL_SPACING_S)
    current = int(nxt[0].get("intRound") or 1) if nxt else 1
    events: dict[str, dict] = {}
    for rnd in range(current, min(36, current + ROUNDS_AHEAD) + 1):
        for e in fetch(f"eventsround.php?id={LEAGUE_ID}&r={rnd}&s={season}").get("events") or []:
            events[e["idEvent"]] = e
        sleep(CALL_SPACING_S)
    for club in HOME_CLUBS:
        for e in fetch(f"eventsnext.php?id={club}").get("events") or []:
            events[e["idEvent"]] = e
        sleep(CALL_SPACING_S)
    return list(events.values()), venue


def evaluate_match(e: dict, venue: dict, *, now: datetime) -> dict[str, str]:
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
    if str(e.get("strPostponed", "no")).lower() == "yes" or e.get("strStatus") in {"PST", "CANC"}:
        out["cancelled"] = "true"
        reasons.append("cancelled_or_postponed")
    if e.get("strStatus") not in {"NS", "PST", "CANC", None, ""}:
        reasons.append(f"not_upcoming_status_{e.get('strStatus')}")
    try:
        start = datetime.fromisoformat(e["strTimestamp"]).replace(tzinfo=UTC).astimezone(TEL_AVIV)
    except (KeyError, ValueError, TypeError):
        start = None
    if start is None:
        reasons.append("start_missing")
    elif start.astimezone(UTC) < now:
        reasons.append("stale_start_in_past")
    else:
        out["event_start"] = start.isoformat()
        out["start_evidence"] = (
            f"TheSportsDB event {e['idEvent']} strTimestamp={e['strTimestamp']} (UTC) -> "
            f"{start.isoformat()}; strTimeLocal ignored (known inconsistent)"
        )
    if str(e.get("idVenue")) != BLOOMFIELD_TSDB_VENUE:
        reasons.append("not_at_bloomfield")
    capacity = int(venue.get("intCapacity") or 0)
    if capacity < MIN_VENUE_CAPACITY:
        reasons.append("venue_capacity_unknown_or_small")
    else:
        out["venue_capacity"] = str(capacity)
    coords = load_venue_coordinates().get(BLOOMFIELD_TICKETING_VENUE)
    if coords is None:
        reasons.append("no_verified_venue_coordinates")
    else:
        out["venue_latitude"], out["venue_longitude"] = f"{coords[0]:.6f}", f"{coords[1]:.6f}"
        out["location_verification"] = f"owner-approved venue_coordinates.csv: {coords[2]}"
    out["rejection_reasons"] = ";".join(reasons)
    out["prediction_eligible"] = "true" if not reasons else "false"
    return out


def enrich_football(rows, events, venue, *, now: datetime, new_row) -> dict[str, int]:
    stamp = now.astimezone(UTC).isoformat()
    stats = {"football_fixtures_seen": len(events), "football_at_bloomfield": 0}
    for e in events:
        if str(e.get("idVenue")) != BLOOMFIELD_TSDB_VENUE:
            continue
        stats["football_at_bloomfield"] += 1
        ev = evaluate_match(e, venue, now=now)
        row = new_row()
        row.update(
            event_key=f"{KEY_PREFIX}{e['idEvent']}",
            event_name=f"{e['strEvent']} - Bloomfield Stadium",
            schedule_retrieved_at=stamp,
            source_url=f"https://www.thesportsdb.com/event/{e['idEvent']}",
            event_date=ev["event_start"][:10] or e.get("dateEvent", ""),
            gis_type="football_thesportsdb",
            location_text="Bloomfield Stadium",
            category=e.get("strLeague") or "",
            **ev,
        )
        rows[row["event_key"]] = row
    return stats
