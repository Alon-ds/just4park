"""Tel Aviv municipal events ingestion: open-data CSV -> normalized CSV -> list[Event].

Source: "Events in DigiTel", a UTF-16 LE, semicolon-separated file with the columns
rn, dt_event, title, NeighborhoodName, merhav, URL. It carries a DATE only. It has no coordinates,
no start/end time, no attendance and no status. This module never invents those values: records
stay "incomplete candidates" (blank fields) and are excluded from prediction-ready Event objects
until a verified enrichment fills the blanks.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import logging
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from services.prediction_service import event_enrich, event_football, event_ticketing
from services.prediction_service.context import Event

logger = logging.getLogger("prediction.event_ingest")

SOURCE_URL = "https://saopendata.blob.core.windows.net/open-data-public-site/events_digitel.csv"
EXPECTED_COLUMNS = ("rn", "dt_event", "title", "NeighborhoodName", "merhav", "URL")
EVENT_COLUMNS = (
    "event_key",
    "event_name",
    "schedule_retrieved_at",
    "event_start",
    "event_end",
    "venue_latitude",
    "venue_longitude",
    "attendance",
    "cancelled",
    "source_url",
    "prediction_eligible",
)
CANDIDATE_COLUMNS = (
    *EVENT_COLUMNS,
    "rejection_reasons",
    "event_date",
    "neighborhood",
    "merhav",
    "gis_object_id",
    "gis_type",
    "start_evidence",
    "location_text",
    "location_verification",
    "venue_capacity",
    "doors_open",
    "duration_minutes",
    "soldout",
    "category",
)
DEFAULT_DIR = Path("data/events")
TEL_AVIV = ZoneInfo("Asia/Jerusalem")
CANCEL_WORDS = ("נדחה", "נדחתה", "בוטל", "מבוטל", "מבוטלת", "ביטול", "cancel", "postpone")
# Source file refreshes about daily (Last-Modified), so poll gently.
DEFAULT_REFRESH_SECONDS = 6 * 3600
MAX_STALE_SECONDS = 36 * 3600


@dataclass(frozen=True)
class SourceRecord:
    rn: str
    event_date: date
    title: str
    neighborhood: str
    merhav: str
    url: str


@dataclass(frozen=True)
class FetchResult:
    body: bytes
    status: int
    content_type: str
    last_modified: str | None
    etag: str | None


def fetch_source(
    url: str = SOURCE_URL, *, timeout: float = 60.0, retries: int = 3, backoff: float = 2.0
) -> FetchResult:
    """Download the raw file with a timeout and exponential-backoff retries."""
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "just4park-events/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                return FetchResult(
                    resp.read(),
                    resp.status,
                    resp.headers.get("Content-Type", ""),
                    resp.headers.get("Last-Modified"),
                    resp.headers.get("ETag"),
                )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            logger.warning(
                json.dumps(
                    {"event": "events_fetch_retry", "attempt": attempt + 1, "error": str(exc)}
                )
            )
            time.sleep(backoff**attempt)
    raise ConnectionError(f"events source unavailable after {retries} attempts: {last}")


def parse_source(body: bytes) -> list[SourceRecord]:
    """Decode (UTF-16 with BOM, falling back to UTF-8) and parse the semicolon CSV.

    Raises ValueError if the header differs from the documented schema or the file is empty, so a
    silent schema change cannot produce garbage events. Rows with unparseable dates are skipped.
    """
    if body[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = body.decode("utf-16")
    else:
        text = body.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    if tuple(reader.fieldnames or ()) != EXPECTED_COLUMNS:
        raise ValueError(f"unexpected source columns: {reader.fieldnames}")
    records: list[SourceRecord] = []
    for row in reader:
        try:
            when = date.fromisoformat((row["dt_event"] or "").strip())
        except ValueError:
            continue
        records.append(
            SourceRecord(
                row["rn"].strip(),
                when,
                (row["title"] or "").strip().strip('"').strip(),
                (row["NeighborhoodName"] or "").strip(),
                (row["merhav"] or "").strip(),
                (row["URL"] or "").strip(),
            )
        )
    if not records:
        raise ValueError("events source contained no records")
    return records


def stable_event_key(record: SourceRecord) -> str:
    """Key from the municipality's own list id + item id (stable across refreshes, unlike `rn`,
    which is just row order). Falls back to a hash of URL/title if the URL lacks them.
    """
    query = parse_qs(urlparse(record.url).query)
    list_id = (query.get("ListID") or query.get("listid") or [""])[0].lower()
    item_id = (query.get("ItemID") or query.get("itemid") or [""])[0]
    if list_id and item_id:
        return f"tlv-{list_id[:8]}-{item_id}"
    return "tlv-h-" + hashlib.sha256(f"{record.url}|{record.title}".encode()).hexdigest()[:16]


def _is_cancelled_title(title: str) -> bool:
    lowered = title.lower()
    return any(word in lowered for word in CANCEL_WORDS)


def _blank_row() -> dict[str, str]:
    row = {c: "" for c in CANDIDATE_COLUMNS}
    row.update(cancelled="false", prediction_eligible="false")
    return row


SIGNIFICANT = (
    "event_name",
    "cancelled",
    "event_date",
    "event_start",
    "venue_latitude",
    "venue_longitude",
    "prediction_eligible",
    "rejection_reasons",
)


def build_rows(
    records: list[SourceRecord],
    retrieved_at: datetime,
    *,
    today: date,
    horizon_days: int = 120,
    previous_latest: dict[str, dict[str, str]] | None = None,
    enrich=None,
) -> list[dict[str, str]]:
    """Candidate rows for upcoming events (today .. today+horizon_days).

    Every row starts ineligible with blank time/coordinates: the CSV feed carries neither. `enrich`
    (see event_enrich) may add verified evidence and flip `prediction_eligible` to true.
    `schedule_retrieved_at` is when this exact version was first seen (kept if nothing significant
    changed). An upcoming event seen before but now missing from every source is kept as a
    withdrawn revision: cancelled=true, ineligible.
    """
    previous_latest = previous_latest or {}
    stamp = retrieved_at.astimezone(UTC).isoformat()
    rows: dict[str, dict[str, str]] = {}
    for rec in records:
        if not today <= rec.event_date <= today + timedelta(days=horizon_days):
            continue
        key = stable_event_key(rec)
        row = _blank_row()
        row.update(
            event_key=key,
            event_name=rec.title,
            schedule_retrieved_at=stamp,
            cancelled="true" if _is_cancelled_title(rec.title) else "false",
            source_url=rec.url,
            event_date=rec.event_date.isoformat(),
            neighborhood=rec.neighborhood,
            merhav=rec.merhav,
            rejection_reasons="no_gis_record_so_no_verified_coordinates_or_start_time",
        )
        rows[key] = row
    if enrich is not None:
        enrich(rows)
    for key, row in rows.items():
        old = previous_latest.get(key)
        if old and all(old.get(c, "") == row.get(c, "") for c in SIGNIFICANT):
            row["schedule_retrieved_at"] = old["schedule_retrieved_at"]
    for key, old in previous_latest.items():
        if key in rows or old.get("rejection_reasons", "").startswith("withdrawn"):
            continue
        old_date = old.get("event_date", "")
        if old_date and old_date >= today.isoformat():
            rows[key] = {
                **old,
                "cancelled": "true",
                "prediction_eligible": "false",
                "rejection_reasons": "withdrawn_by_source",
                "schedule_retrieved_at": stamp,
            }
    return sorted(rows.values(), key=lambda r: (r["event_date"], r["event_key"]))


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _render(rows: list[dict[str, str]], columns: tuple[str, ...]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _render_venue_candidates(rows: list[dict[str, str]]) -> str:
    """Helper for the owner: verified addresses with event counts, to pick large venues from.
    Fill capacity + source_url in reference/large_venues.csv and set status=approved."""
    seen: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        if r["venue_latitude"] and r["location_text"]:
            seen.setdefault(r["location_text"], []).append(r)
    out = [
        {
            "address": a,
            "events_upcoming": str(len(v)),
            "sample_titles": " | ".join(x["event_name"][:40] for x in v[:3]),
        }
        for a, v in sorted(seen.items(), key=lambda kv: -len(kv[1]))
    ]
    return _render(out, ("address", "events_upcoming", "sample_titles"))


def _read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _latest_by_key(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    latest: dict[str, dict[str, str]] = {}
    for row in rows:
        k = row["event_key"]
        if k not in latest or latest[k]["schedule_retrieved_at"] <= row["schedule_retrieved_at"]:
            latest[k] = row
    return latest


def _archive_s3(paths: list[Path], retrieved_at: datetime) -> bool:
    from services.shared.config import settings

    if not (settings.S3_ARCHIVE_ENABLED and settings.S3_DATA_BUCKET):
        return False
    import boto3

    client = boto3.client("s3")
    prefix = f"raw/events/tel-aviv/{retrieved_at:%Y/%m/%d}"
    for path in paths:
        client.upload_file(str(path), settings.S3_DATA_BUCKET, f"{prefix}/{path.name}")
    return True


def refresh_events(
    *,
    directory: Path = DEFAULT_DIR,
    url: str = SOURCE_URL,
    now: datetime | None = None,
    fetch=fetch_source,
    gis_fetch=event_enrich.http_json,
    ticketing_fetch=event_ticketing.http_get_json,
    football_fetch=event_football.http_get,
    large_venues: dict[str, int] | None = None,
) -> dict[str, object]:
    """One full refresh. Returns a structured summary; on source failure keeps the last good CSV."""
    now = now or datetime.now(UTC)
    status_path = directory / "status.json"
    try:
        result = fetch(url)
        records = parse_source(result.body)
    except (ConnectionError, ValueError) as exc:
        summary: dict[str, object] = {
            "event": "events_refresh_failed",
            "error": str(exc),
            "fallback": "kept_last_csv",
        }
        logger.error(json.dumps(summary, ensure_ascii=False))
        return summary
    digest = hashlib.sha256(result.body).hexdigest()
    raw_path = directory / "raw" / f"events_digitel_{now:%Y%m%dT%H%M%SZ}_{digest[:12]}.csv"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_bytes(result.body)  # untouched bytes, for audit

    today = now.astimezone(TEL_AVIV).date()
    horizon = today + timedelta(days=120)
    events_path = directory / "events.csv"
    history_path = directory / "events_history.csv"
    history = _read_rows(history_path)
    enrich_stats: dict[str, int] = {}
    if large_venues is None:
        large_venues = event_enrich.load_large_venues()
    try:
        registry = event_enrich.load_address_registry(directory, now, gis_fetch)
        features = event_enrich.fetch_gis_events(gis_fetch)
    except ConnectionError as exc:
        # Missing coverage is not proof of "no events": keep the last good files untouched.
        summary = {
            "event": "events_refresh_failed",
            "error": str(exc),
            "fallback": "kept_last_csv",
        }
        logger.error(json.dumps(summary, ensure_ascii=False))
        return summary
    ticketing = None
    try:
        ticketing = event_ticketing.fetch_ticketing(ticketing_fetch)
    except ConnectionError as exc:
        # Keep last known ticketing rows untouched rather than treating an outage as cancellations.
        logger.warning(json.dumps({"event": "ticketing_unavailable", "error": str(exc)}))
    football = None
    try:
        football = event_football.fetch_fixtures(now, football_fetch)
    except ConnectionError as exc:
        logger.warning(json.dumps({"event": "football_unavailable", "error": str(exc)}))
    (directory / "raw").mkdir(parents=True, exist_ok=True)
    if football:
        (directory / "raw" / f"football_{now:%Y%m%dT%H%M%SZ}.json").write_text(
            json.dumps({"venue": football[1], "events": football[0]}, ensure_ascii=False),
            encoding="utf-8",
        )
    if ticketing:
        (directory / "raw" / f"ticketing_{now:%Y%m%dT%H%M%SZ}.json").write_text(
            json.dumps(
                {"venues": list(ticketing[0].values()), "presentations": ticketing[1]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    gis_raw = directory / "raw" / f"gis_layer410_{now:%Y%m%dT%H%M%SZ}.json"
    gis_raw.write_text(json.dumps(features, ensure_ascii=False), encoding="utf-8")

    def key_for(url: str, fallback: str) -> str:
        return stable_event_key(SourceRecord("", today, fallback, "", "", url))

    def enrich(rows: dict[str, dict[str, str]]) -> None:
        enrich_stats.update(
            event_enrich.enrich_rows(
                rows,
                features,
                registry,
                now=now,
                key_for_url=key_for,
                new_row=_blank_row,
                large_venues=large_venues,
            )
        )
        latest = _latest_by_key(history)
        if ticketing:
            enrich_stats.update(
                event_ticketing.enrich_ticketing(
                    rows, ticketing[0], ticketing[1], registry, now=now, new_row=_blank_row
                )
            )
        else:
            for k, old in latest.items():
                if k.startswith(event_ticketing.KEY_PREFIX) and k not in rows:
                    rows[k] = dict(old)
        if football:
            enrich_stats.update(
                event_football.enrich_football(
                    rows, football[0], football[1], now=now, new_row=_blank_row
                )
            )
        else:
            for k, old in latest.items():
                if k.startswith(event_football.KEY_PREFIX) and k not in rows:
                    rows[k] = dict(old)
        for k in [
            k
            for k, r in rows.items()
            if r["event_date"] and not today <= date.fromisoformat(r["event_date"]) <= horizon
        ]:
            del rows[k]

    rows = build_rows(
        records, now, today=today, previous_latest=_latest_by_key(history), enrich=enrich
    )
    prior = {(r["event_key"], r["schedule_retrieved_at"]) for r in history}
    new_versions = [r for r in rows if (r["event_key"], r["schedule_retrieved_at"]) not in prior]
    eligible = [r for r in rows if r["prediction_eligible"] == "true"]
    rejected = [r for r in rows if r["prediction_eligible"] != "true"]
    reasons: dict[str, int] = {}
    for r in rejected:
        for reason in filter(None, r["rejection_reasons"].split(";")):
            reasons[re.sub(r"_\d+m$", "_Nm", reason)] = (
                reasons.get(re.sub(r"_\d+m$", "_Nm", reason), 0) + 1
            )
    # Append-only history keeps every revision so old forecasts can be re-evaluated without leakage.
    _atomic_write(history_path, _render([*history, *new_versions], CANDIDATE_COLUMNS))
    _atomic_write(directory / "candidates.csv", _render(rows, CANDIDATE_COLUMNS))
    _atomic_write(directory / "rejected.csv", _render(rejected, CANDIDATE_COLUMNS))
    _atomic_write(directory / "venue_candidates.csv", _render_venue_candidates(rows))
    _atomic_write(events_path, _render(eligible, EVENT_COLUMNS))
    ready = len(load_event_plan(events_path))
    summary = {
        "event": "events_refresh_ok",
        "url": url,
        "http_status": result.status,
        "content_type": result.content_type,
        "source_last_modified": result.last_modified,
        "source_sha256": digest,
        "records_downloaded": len(records),
        "upcoming_candidates": len(rows),
        "accepted_prediction_eligible": len(eligible),
        "rejected": len(rejected),
        "rejection_reason_counts": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
        **{f"enrich_{k}": v for k, v in enrich_stats.items()},
        "new_or_changed_versions": len(new_versions),
        "prediction_ready_events": ready,
        "retrieved_at": now.astimezone(UTC).isoformat(),
        "s3_archived": False,
    }
    try:
        summary["s3_archived"] = _archive_s3(
            [raw_path, gis_raw, events_path, directory / "rejected.csv"], now
        )
    except Exception as exc:  # archive failure must not block the local refresh
        summary["s3_error"] = str(exc)
    _atomic_write(status_path, json.dumps(summary, ensure_ascii=False, indent=2))
    logger.info(json.dumps(summary, ensure_ascii=False))
    return summary


def source_freshness(
    directory: Path = DEFAULT_DIR, now: datetime | None = None
) -> dict[str, object]:
    """Report age of the last successful refresh. `fresh` is False when missing or too old."""
    now = now or datetime.now(UTC)
    path = directory / "status.json"
    if not path.exists():
        return {"fresh": False, "age_seconds": None, "reason": "no successful refresh recorded"}
    status = json.loads(path.read_text(encoding="utf-8"))
    age = (now - datetime.fromisoformat(status["retrieved_at"])).total_seconds()
    return {
        "fresh": age <= MAX_STALE_SECONDS,
        "age_seconds": age,
        "max_age_seconds": MAX_STALE_SECONDS,
    }


_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T")


def _aware(value: str) -> datetime | None:
    if not value or not _TIME_RE.match(value):
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo is not None else None  # naive times are not trusted


def _float(value: str) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def load_event_plan(path: str | Path = DEFAULT_DIR / "events.csv") -> list[Event]:
    """Build prediction-ready Event objects. Only rows with prediction_eligible=true qualify.

    Reliability gate: an Event needs a timezone-aware retrieval time and start, verified in-city
    coordinates (`prediction_eligible` is only set by event_enrich after every gate passed) and a
    valid end if present. A *later* ineligible revision of an event that was once eligible (cancelled,
    postponed, withdrawn, now contradictory) becomes a cancelled tombstone Event with the later
    known_at, so it supersedes the earlier version without rewriting what older forecasts knew.
    Rows that were never eligible produce nothing. Pass events_history.csv for all revisions.
    """
    rows = sorted(
        _read_rows(Path(path)), key=lambda r: (r["event_key"], r.get("schedule_retrieved_at", ""))
    )
    events: list[Event] = []
    last_good: dict[str, Event] = {}
    for row in rows:
        known_at = _aware(row.get("schedule_retrieved_at", ""))
        if known_at is None:
            continue
        key = row["event_key"]
        if row.get("prediction_eligible", "").lower() != "true":
            if key in last_good:
                prev = last_good.pop(key)
                events.append(
                    Event(
                        key=key,
                        known_at=known_at,
                        starts_at=prev.starts_at,
                        ends_at=prev.ends_at,
                        lat=prev.lat,
                        lon=prev.lon,
                        cancelled=True,
                        attendance=prev.attendance,
                    )
                )
            continue
        start = _aware(row.get("event_start", ""))
        end = _aware(row.get("event_end", ""))
        lat, lon = _float(row.get("venue_latitude", "")), _float(row.get("venue_longitude", ""))
        if start is None or lat is None or lon is None:
            continue
        if not (31.9 <= lat <= 32.3 and 34.6 <= lon <= 35.0) or (end and end < start):
            continue
        attendance = row.get("attendance", "")
        event = Event(
            key=key,
            known_at=known_at,
            starts_at=start,
            ends_at=end,
            lat=lat,
            lon=lon,
            cancelled=row.get("cancelled", "").lower() == "true",
            attendance=int(attendance) if attendance.isdigit() else None,
            source_coverage_verified=True,
        )
        events.append(event)
        last_good[key] = event
    return events


def event_context_for_lot(
    events: list[Event], *, issued_at: datetime, arrival_at: datetime, lat: float, lon: float
) -> dict[str, object]:
    """Entry into Prediction V1: event features as the `context` dict that V1 consumes.

    Coverage is never "verified" because the municipal feed lacks coordinates and times, so absence
    of an active event is reported as unknown (None), not as "no event".
    """
    from services.prediction_service.context import aggregate_event_impact

    f = aggregate_event_impact(
        events,
        issued_at=issued_at,
        arrival_at=arrival_at,
        lat=lat,
        lon=lon,
        source_coverage_verified=False,
    )
    return {
        "event_active": f.event_active,
        "active_event_count": f.active_event_count,
        "event_distance_m": f.nearest_event_distance_m,
        "event_phase": f.event_phase,
        "event_source_coverage": f.event_source_coverage,
        "expected_event_attendance": f.total_known_expected_attendance or None,
    }


async def run_forever(directory: Path = DEFAULT_DIR) -> None:
    """Refresh on a configurable interval (EVENTS_REFRESH_INTERVAL_SECONDS, default 6 h)."""
    interval = max(
        900, int(os.environ.get("EVENTS_REFRESH_INTERVAL_SECONDS", DEFAULT_REFRESH_SECONDS))
    )
    while True:
        started = time.monotonic()
        await asyncio.to_thread(refresh_events, directory=directory)
        logger.info(json.dumps({"event": "events_freshness", **source_freshness(directory)}))
        await asyncio.sleep(max(0.0, interval - (time.monotonic() - started)))


def main() -> None:
    import sys

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if "--once" in sys.argv:
        print(json.dumps(refresh_events(), ensure_ascii=False, indent=2))
    else:
        asyncio.run(run_forever())


if __name__ == "__main__":
    main()
