"""Read-only provider probes; no production database writes."""

import hashlib
import json
from datetime import UTC, datetime

import httpx

from services.prediction_service.sources import SOURCES, Source


def fetch_sample(client: httpx.Client, source: Source, year: int) -> dict:
    """Fetch a tiny sample (two records, or one year of holidays) from a candidate source and
    summarize what came back, to check that the source is reachable and has the expected shape.
    Read-only.
    """
    arcgis_params: dict[str, str | int] = {
        "where": "1=1",
        "outFields": "*",
        "returnGeometry": "false",
        "resultRecordCount": 2,
        "f": "json",
    }
    hebcal_params: dict[str, str | int] = {
        "v": 1,
        "cfg": "json",
        "year": year,
        "maj": "on",
        "min": "on",
        "mod": "on",
        "i": "on",
    }
    if source.key.startswith("tlv_"):
        params: dict[str, str | int] = arcgis_params
        key = "features"
    elif source.key == "hebcal":
        params = hebcal_params
        key = "items"
    else:
        raise ValueError("Discovery source is not a verified JSON endpoint")
    response = client.get(source.url, params=params)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or "error" in payload:
        raise ValueError("Provider returned an error or invalid envelope")
    records = payload.get(key)
    if not isinstance(records, list) or any(not isinstance(r, dict) for r in records):
        raise ValueError("Invalid record collection")
    return {
        "source": source.key,
        "fetched_at": datetime.now(UTC).isoformat(),
        "sample_count": len(records),
        "fields": sorted(
            {
                str(k)
                for r in records[:2]
                for k in (
                    r.get("attributes", r) if isinstance(r.get("attributes", r), dict) else {}
                )
            }
        ),
        "payload_sha256": hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(),
        "truncated": bool(payload.get("exceededTransferLimit")),
        "http_status": response.status_code,
    }


def probe_all(client: httpx.Client, year: int) -> list[dict]:
    """Run `fetch_sample` for the Tel Aviv sources and the holiday calendar. A source that fails is
    reported as "unverified" with the error type instead of stopping the run.
    """
    results = []
    for source in SOURCES:
        if not (source.key.startswith("tlv_") or source.key == "hebcal"):
            continue
        try:
            results.append(fetch_sample(client, source, year))
        except (httpx.HTTPError, ValueError) as exc:
            results.append(
                {
                    "source": source.key,
                    "error_type": type(exc).__name__,
                    "status": "unverified",
                }
            )
    return results
