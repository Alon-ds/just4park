"""Independent EventBridge-scheduled Tel Aviv GIS collector writing directly to S3."""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import logging
import math
import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import boto3
import httpx
import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

SOURCE_ID = "tel-aviv-gis-layer-970"
SCHEMA_VERSION = 2
GIS_URL = os.getenv(
    "GIS_URL",
    "https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970/query",
)
S3_BUCKET = os.getenv("S3_DATA_BUCKET", "")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
HTTP_TIMEOUT_SECONDS = 25.0
TRANSPORT: httpx.BaseTransport | None = None
S3_CLIENT: Any | None = None
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
PROVIDER_TZ = ZoneInfo("Asia/Jerusalem")
QUERY_PARAMS = {"where": "1=1", "outFields": "*", "f": "json", "outSR": "4326"}
STATUS_MAP = {
    "פנוי": "AVAILABLE",
    "מעט": "LIMITED",
    "מעט מקומות": "LIMITED",
    "מלא": "FULL",
    "סגור": "CLOSED",
}


def _scheduled_at(event: dict[str, Any]) -> datetime:
    """The scheduled time of the run, from the event (`scheduled_at` or EventBridge's `time`), as a
    UTC datetime. It is required and must have a time zone, so that the same run always gets the
    same cycle id.
    """
    value = event.get("scheduled_at") or event.get("time")
    if not isinstance(value, str) or not value.strip():
        raise ValueError("scheduled_at is required for deterministic cycle identity")
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("scheduled_at must include a timezone")
    return parsed.astimezone(UTC)


def collection_cycle_id(source_id: str, scheduled_at: str | datetime) -> str:
    """Return a stable UUID for one source and scheduled UTC instant."""
    moment = (
        scheduled_at
        if isinstance(scheduled_at, datetime)
        else _scheduled_at({"scheduled_at": scheduled_at})
    )
    if moment.tzinfo is None:
        raise ValueError("scheduled_at must include a timezone")
    canonical = moment.astimezone(UTC).isoformat(timespec="microseconds")
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source_id}|{canonical}"))


def object_keys(
    cycle_id: str,
    scheduled_at: str | datetime,
    archive_prefix: str = "",
) -> dict[str, str]:
    """The S3 keys of one collection cycle (raw file, Parquet file and the latest-cycle pointer),
    built from the cycle id and the scheduled time. The optional prefix is empty or
    "validation".
    """
    if archive_prefix not in {"", "validation"}:
        raise ValueError("archive_prefix must be empty or validation")
    moment = (
        scheduled_at
        if isinstance(scheduled_at, datetime)
        else _scheduled_at({"scheduled_at": scheduled_at})
    ).astimezone(UTC)
    partition = f"year={moment:%Y}/month={moment:%m}/day={moment:%d}/collection_cycle_id={cycle_id}"
    root = f"{archive_prefix}/" if archive_prefix else ""
    return {
        "raw": f"{root}raw/gis/{partition}.json.gz",
        "parquet": f"{root}analytics/gis-v2/{partition}.parquet",
        "latest": f"{root}manifests/gis/latest.json",
    }


def _text(value: Any) -> str | None:
    """The value as text: a non-empty string, or a number written as a string; otherwise None."""
    if isinstance(value, str):
        return value or None
    if isinstance(value, int | float) and not isinstance(value, bool):
        return str(value)
    return None


def _number(value: Any) -> float | None:
    """The value as a finite float, or None when it is not a valid number (booleans are rejected)."""
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _capacity(value: Any) -> int | None:
    """The value as a whole number of spots between 0 and 2,147,483,647, or None when it is not
    valid.
    """
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    if isinstance(value, float) and not value.is_integer():
        return None
    try:
        result = int(value)
    except (ValueError, OverflowError):
        return None
    return result if 0 <= result <= 2_147_483_647 else None


def _observed_at(epoch_ms: Any, fetched_at: datetime) -> datetime | None:
    """Convert the provider's observation time to UTC. The GIS stores the local wall-clock time as
    an epoch value, so it is read in the provider time zone first. Returns None for an invalid
    value or one in the future.
    """
    if not isinstance(epoch_ms, int) or isinstance(epoch_ms, bool) or epoch_ms <= 0:
        return None
    try:
        encoded = EPOCH + timedelta(milliseconds=epoch_ms)
        value = encoded.replace(tzinfo=None).replace(tzinfo=PROVIDER_TZ).astimezone(UTC)
    except OverflowError:
        return None
    return value if value <= fetched_at else None


def _normalize_feature(feature: dict[str, Any], fetched_at: datetime) -> dict[str, Any] | None:
    """Convert one GIS feature to a clean record: id, name, position, status, capacity, tariffs
    with their texts and windows, address, notes and hours. A feature without an id or with an
    invalid position gives None, and a status without a valid observation time becomes UNKNOWN.
    """
    attrs = feature.get("attributes") or {}
    geometry = feature.get("geometry") or {}
    source_lot_id = attrs.get("code_achoza")
    lat, lon = _number(geometry.get("y")), _number(geometry.get("x"))
    if (
        source_lot_id is None
        or lat is None
        or lon is None
        or not -90 <= lat <= 90
        or not -180 <= lon <= 180
    ):
        return None

    epoch_ms = attrs.get("tr_status_chenyon")
    provider_status = STATUS_MAP.get(str(attrs.get("status_chenyon") or "").strip(), "UNKNOWN")
    observed = _observed_at(epoch_ms, fetched_at)
    occupancy_status = provider_status if observed is not None else "UNKNOWN"
    return {
        "lot_id": str(source_lot_id),
        "name": str(attrs.get("shem_chenyon") or f"Lot {source_lot_id}"),
        "lat": lat,
        "lon": lon,
        "status": provider_status,
        "occupancy_status": occupancy_status,
        "observed_at": observed.isoformat() if observed else None,
        "provider_observed_at_ms": epoch_ms if isinstance(epoch_ms, int) else None,
        "capacity": _capacity(attrs.get("mispar_mekomot_bchenyon")),
        "tariff_day": _number(attrs.get("taarif_yom")),
        "tariff_day_text": _text(attrs.get("taarif_yom")),
        "tariff_day_window": _text(attrs.get("chalon_taarif_yom")),
        "tariff_night": _number(attrs.get("taarif_layla")),
        "tariff_night_text": _text(attrs.get("taarif_layla")),
        "tariff_night_window": _text(attrs.get("chalon_zman_taarif_layla")),
        "tariff_daily": _number(attrs.get("taarif_yomi")),
        "tariff_daily_text": _text(attrs.get("taarif_yomi")),
        "tariff_daily_window": _text(attrs.get("chalon_zman_taarif_yomi")),
        "tariff_monthly_day_text": _text(attrs.get("taarif_yom_manuy_chodshi")),
        "tariff_monthly_day_window": _text(attrs.get("chalon_zman_yom_taarif_yomi")),
        "tariff_monthly_night_text": _text(attrs.get("taarif_layla_manuy_chodshi")),
        "tariff_monthly_night_window": _text(attrs.get("chalon_zman_layal_taarif_yomi")),
        "address": _text(attrs.get("ktovet")),
        "tariff_notes": _text(attrs.get("hearot_taarif")),
        "opening_hours": _text(attrs.get("chalon_zman_chenyon_patoach")),
        "source_imported_at": _text(attrs.get("date_import")),
    }


def _parse_features(features: Any, fetched_at: datetime) -> list[dict[str, Any]]:
    """Convert all the features of a GIS response to records. Invalid features are skipped. A
    response without a features list, with a repeated lot id, or with no valid lot at all is an
    error, so a bad response is never archived as a good one.
    """
    if not isinstance(features, list):
        raise ValueError("GIS response is missing its features array")
    records = []
    lot_ids = set()
    for feature in features:
        if not isinstance(feature, dict):
            continue
        row = _normalize_feature(feature, fetched_at)
        if row is None:
            continue
        if row["lot_id"] in lot_ids:
            raise ValueError("GIS response contains duplicate parking lot identifiers")
        lot_ids.add(row["lot_id"])
        records.append(row)
    if not records:
        raise ValueError("GIS response contained no valid parking lots")
    return records


def _canonical_json(payload: dict[str, Any]) -> bytes:
    """The payload as JSON bytes in a fixed form (sorted keys, no extra spaces, UTF-8), so the same
    data always gives the same bytes.
    """
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def _raw_bytes(payload: dict[str, Any]) -> bytes:
    """The payload as gzip-compressed canonical JSON with a fixed header, so the same data always
    gives the same file.
    """
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as stream:
        stream.write(_canonical_json(payload))
    return output.getvalue()


def _parquet_bytes(payload: dict[str, Any]) -> bytes:
    """The records as Parquet bytes with a fixed schema (one row per lot, with the cycle id and
    times).
    """
    schema = pa.schema(
        [
            ("schema_version", pa.int16()),
            ("collection_cycle_id", pa.string()),
            ("scheduled_at", pa.timestamp("us", tz="UTC")),
            ("fetched_at", pa.timestamp("us", tz="UTC")),
            ("lot_source_id", pa.string()),
            ("name", pa.string()),
            ("latitude", pa.float64()),
            ("longitude", pa.float64()),
            ("status", pa.string()),
            ("occupancy_status", pa.string()),
            ("observed_at", pa.timestamp("us", tz="UTC")),
            ("provider_observed_at_ms", pa.int64()),
            ("capacity", pa.int64()),
            ("tariff_day", pa.float64()),
            ("tariff_day_text", pa.string()),
            ("tariff_day_window", pa.string()),
            ("tariff_night", pa.float64()),
            ("tariff_night_text", pa.string()),
            ("tariff_night_window", pa.string()),
            ("tariff_daily", pa.float64()),
            ("tariff_daily_text", pa.string()),
            ("tariff_daily_window", pa.string()),
            ("tariff_monthly_day_text", pa.string()),
            ("tariff_monthly_day_window", pa.string()),
            ("tariff_monthly_night_text", pa.string()),
            ("tariff_monthly_night_window", pa.string()),
            ("address", pa.string()),
            ("tariff_notes", pa.string()),
            ("opening_hours", pa.string()),
            ("source_imported_at", pa.string()),
            ("source", pa.string()),
        ]
    )
    scheduled = datetime.fromisoformat(payload["scheduled_at"])
    fetched = datetime.fromisoformat(payload["fetched_at"])
    rows = []
    for record in payload["records"]:
        rows.append(
            {
                "schema_version": int(payload.get("schema_version", 1)),
                "collection_cycle_id": payload["collection_cycle_id"],
                "scheduled_at": scheduled,
                "fetched_at": fetched,
                "lot_source_id": record["lot_id"],
                "name": record["name"],
                "latitude": record["lat"],
                "longitude": record["lon"],
                "status": record["status"],
                "occupancy_status": record["occupancy_status"],
                "observed_at": datetime.fromisoformat(record["observed_at"])
                if record["observed_at"]
                else None,
                "provider_observed_at_ms": record["provider_observed_at_ms"],
                "capacity": record["capacity"],
                "tariff_day": record["tariff_day"],
                "tariff_day_text": record.get("tariff_day_text"),
                "tariff_day_window": record.get("tariff_day_window"),
                "tariff_night": record["tariff_night"],
                "tariff_night_text": record.get("tariff_night_text"),
                "tariff_night_window": record.get("tariff_night_window"),
                "tariff_daily": record["tariff_daily"],
                "tariff_daily_text": record.get("tariff_daily_text"),
                "tariff_daily_window": record.get("tariff_daily_window"),
                "tariff_monthly_day_text": record.get("tariff_monthly_day_text"),
                "tariff_monthly_day_window": record.get("tariff_monthly_day_window"),
                "tariff_monthly_night_text": record.get("tariff_monthly_night_text"),
                "tariff_monthly_night_window": record.get("tariff_monthly_night_window"),
                "address": record["address"],
                "tariff_notes": record["tariff_notes"],
                "opening_hours": record["opening_hours"],
                "source_imported_at": record["source_imported_at"],
                "source": SOURCE_ID,
            }
        )
    table = pa.Table.from_pylist(rows, schema=schema)
    output = io.BytesIO()
    pq.write_table(table, output, compression="zstd", version="2.6")
    return output.getvalue()


def _sha256(data: bytes) -> str:
    """SHA-256 checksum of the bytes as hex."""
    return hashlib.sha256(data).hexdigest()


def _read_optional(s3: Any, key: str, cycle_id: str) -> tuple[bytes, str] | None:
    """Read an object of this cycle from S3, or None if it does not exist. The content, the stored
    checksum, the cycle id and the version id are all verified, and any mismatch is an error.
    """
    try:
        response = s3.get_object(Bucket=S3_BUCKET, Key=key)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"NoSuchKey", "NotFound", "404"} or status == 404:
            return None
        raise
    body = response["Body"]
    try:
        data = body.read()
    finally:
        body.close()
    digest = _sha256(data)
    metadata = response.get("Metadata", {})
    if metadata.get("sha256") != digest or metadata.get("collection-cycle-id") != cycle_id:
        raise RuntimeError("existing cycle object failed content or identity verification")
    s3_checksum = response.get("ChecksumSHA256")
    if s3_checksum and s3_checksum != base64.b64encode(hashlib.sha256(data).digest()).decode(
        "ascii"
    ):
        raise RuntimeError("existing cycle object failed the S3 SHA-256 checksum")
    if not response.get("VersionId"):
        raise RuntimeError("versioned S3 bucket did not return an object version")
    return data, response["VersionId"]


def _put_once(s3: Any, key: str, data: bytes, cycle_id: str) -> tuple[str, bool]:
    """Write an object only if it does not exist yet (conditional write with a checksum), then read
    it back and verify it. If the object already exists, it is verified instead. Returns the
    version id and whether it already existed.
    """
    digest = _sha256(data)
    try:
        response = s3.put_object(
            Bucket=S3_BUCKET,
            Key=key,
            Body=data,
            ContentType="application/octet-stream",
            ServerSideEncryption="AES256",
            IfNoneMatch="*",
            ChecksumAlgorithm="SHA256",
            ChecksumSHA256=base64.b64encode(hashlib.sha256(data).digest()).decode("ascii"),
            Metadata={"sha256": digest, "collection-cycle-id": cycle_id},
        )
        version_id = response.get("VersionId")
        if not version_id:
            raise RuntimeError("versioned S3 bucket did not return an object version")
        verified = _read_optional(s3, key, cycle_id)
        if verified is None or verified[1] != version_id or _sha256(verified[0]) != digest:
            raise RuntimeError("S3 object read-back verification failed")
        return version_id, False
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code not in {"PreconditionFailed", "ConditionalRequestConflict"} and status not in {
            409,
            412,
        }:
            raise
        existing = _read_optional(s3, key, cycle_id)
        if existing is None or _sha256(existing[0]) != digest:
            raise RuntimeError(
                "conditional S3 write found an object with different content"
            ) from exc
        return existing[1], True


def _decode_existing_cycle(data: bytes, cycle_id: str) -> dict[str, Any]:
    """Read the raw file of an existing cycle and check that it belongs to the same cycle id."""
    payload = json.loads(gzip.decompress(data))
    if payload.get("collection_cycle_id") != cycle_id:
        raise RuntimeError("existing raw object belongs to a different collection cycle")
    return payload


def _upgrade_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Recover normalized tariff text from the immutable original GIS response."""
    if int(payload.get("schema_version", 1)) >= SCHEMA_VERSION:
        return payload
    fetched_at = datetime.fromisoformat(payload["fetched_at"])
    source_features = payload.get("raw_source_payload", {}).get("features", [])
    if not isinstance(source_features, list):
        source_features = []
    recovered = (
        {row["lot_id"]: row for row in _parse_features(source_features, fetched_at)}
        if source_features
        else {}
    )
    tariff_fields = (
        "tariff_day",
        "tariff_day_text",
        "tariff_day_window",
        "tariff_night",
        "tariff_night_text",
        "tariff_night_window",
        "tariff_daily",
        "tariff_daily_text",
        "tariff_daily_window",
        "tariff_monthly_day_text",
        "tariff_monthly_day_window",
        "tariff_monthly_night_text",
        "tariff_monthly_night_window",
        "tariff_notes",
        "source_imported_at",
    )
    for row in payload.get("records", []):
        source = recovered.get(str(row.get("lot_id")))
        if source is None:
            continue
        for field in tariff_fields:
            row[field] = source.get(field)
    payload["schema_version"] = SCHEMA_VERSION
    return payload


def _read_latest(s3: Any, key: str) -> tuple[dict[str, Any], str] | None:
    """Read the latest-cycle pointer (manifest) and verify its checksum. Returns the manifest and
    its ETag, or None when there is none.
    """
    try:
        response = s3.get_object(Bucket=S3_BUCKET, Key=key)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"NoSuchKey", "NotFound", "404"} or status == 404:
            return None
        raise
    body = response["Body"]
    try:
        data = body.read()
    finally:
        body.close()
    digest = _sha256(data)
    if response.get("Metadata", {}).get("sha256") != digest:
        raise RuntimeError("latest-cycle manifest failed SHA-256 verification")
    if not response.get("VersionId") or not response.get("ETag"):
        raise RuntimeError("latest-cycle manifest is missing its version or ETag")
    return json.loads(data), response["ETag"]


def _publish_latest(s3: Any, key: str, manifest: dict[str, Any]) -> bool:
    """Publish a verified cycle pointer without allowing an older cycle to regress it."""
    candidate_time = _scheduled_at({"scheduled_at": manifest["scheduled_at"]})
    data = _canonical_json(manifest)
    digest = _sha256(data)
    for _attempt in range(3):
        existing = _read_latest(s3, key)
        condition: dict[str, str]
        if existing is None:
            condition = {"IfNoneMatch": "*"}
        else:
            previous, etag = existing
            previous_time = _scheduled_at({"scheduled_at": previous["scheduled_at"]})
            if previous_time >= candidate_time:
                return False
            condition = {"IfMatch": etag}
        try:
            response = s3.put_object(
                Bucket=S3_BUCKET,
                Key=key,
                Body=data,
                ContentType="application/json",
                ServerSideEncryption="AES256",
                ChecksumAlgorithm="SHA256",
                ChecksumSHA256=base64.b64encode(hashlib.sha256(data).digest()).decode("ascii"),
                Metadata={"sha256": digest, "collection-cycle-id": manifest["collection_cycle_id"]},
                **condition,
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"PreconditionFailed", "ConditionalRequestConflict"} or status in {
                409,
                412,
            }:
                continue
            raise
        published = _read_latest(s3, key)
        if (
            published is None
            or published[0].get("collection_cycle_id") != manifest["collection_cycle_id"]
            or _sha256(_canonical_json(published[0])) != digest
            or published[0].get("raw_version_id") != manifest["raw_version_id"]
            or published[0].get("parquet_version_id") != manifest["parquet_version_id"]
            or published[1] != response.get("ETag")
        ):
            raise RuntimeError("latest-cycle manifest read-back verification failed")
        return True
    latest = _read_latest(s3, key)
    if latest and _scheduled_at({"scheduled_at": latest[0]["scheduled_at"]}) >= candidate_time:
        return False
    raise RuntimeError("latest-cycle manifest update conflicted repeatedly")


def _client() -> Any:
    """The S3 client (a test client if one is set)."""
    return S3_CLIENT or boto3.client("s3", region_name=AWS_REGION)


def _publish_metrics(record_count: int, unknown_count: int, collector_name: str) -> None:
    """Send the success metrics of the collection (records and unknown-status lots) to CloudWatch.
    A failure is not allowed to fail the run.
    """
    try:
        boto3.client("cloudwatch", region_name=AWS_REGION).put_metric_data(
            Namespace="Just4Park/GIS",
            MetricData=[
                {
                    "MetricName": "SuccessfulCollection",
                    "Value": 1,
                    "Unit": "Count",
                    "Dimensions": [{"Name": "Collector", "Value": collector_name}],
                },
                {
                    "MetricName": "RecordsCollected",
                    "Value": record_count,
                    "Unit": "Count",
                    "Dimensions": [{"Name": "Collector", "Value": collector_name}],
                },
                {
                    "MetricName": "UnknownOccupancyRecords",
                    "Value": unknown_count,
                    "Unit": "Count",
                    "Dimensions": [{"Name": "Collector", "Value": collector_name}],
                },
            ],
        )
    except Exception as exc:  # metrics must not turn an archived cycle into a duplicate failure
        logger.warning("GIS collection metrics publish failed (%s)", type(exc).__name__)


def handler(event: dict[str, Any] | None, context: Any) -> dict[str, Any]:
    """The Lambda entry point, run on a schedule. It fetches the Tel Aviv parking layer, normalizes
    the records, writes the raw and the Parquet files of the cycle to S3 (once, and verified; a
    repeated run of the same cycle reuses them), moves the latest-cycle pointer forward without
    ever moving it back, publishes metrics, and returns a summary.
    """
    if not S3_BUCKET:
        raise RuntimeError("S3_DATA_BUCKET is required")
    event = event or {}
    scheduled = _scheduled_at(event)
    scheduled_text = scheduled.isoformat(timespec="microseconds")
    cycle_id = collection_cycle_id(SOURCE_ID, scheduled)
    archive_prefix = event.get("archive_prefix", "")
    if not isinstance(archive_prefix, str):
        raise ValueError("archive_prefix must be empty or validation")
    keys = object_keys(cycle_id, scheduled, archive_prefix)
    collector_name = (
        "gis-collector-validation" if archive_prefix == "validation" else "gis-collector"
    )
    s3 = _client()

    existing_raw = _read_optional(s3, keys["raw"], cycle_id)
    duplicate = existing_raw is not None
    if existing_raw is None:
        with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS, transport=TRANSPORT) as client:
            response = client.get(GIS_URL, params=QUERY_PARAMS)
            response.raise_for_status()
            source_payload = response.json()
        if not isinstance(source_payload, dict):
            raise ValueError("GIS response root must be a JSON object")
        if "features" not in source_payload or not isinstance(source_payload["features"], list):
            raise ValueError("GIS response must contain a features array")
        fetched_at = datetime.now(UTC)
        records = _parse_features(source_payload.get("features"), fetched_at)
        payload = {
            "schema_version": SCHEMA_VERSION,
            "source": SOURCE_ID,
            "collection_cycle_id": cycle_id,
            "scheduled_at": scheduled_text,
            "fetched_at": fetched_at.isoformat(timespec="microseconds"),
            "source_feature_count": len(source_payload["features"]),
            "record_count": len(records),
            "unknown_occupancy_count": sum(row["occupancy_status"] == "UNKNOWN" for row in records),
            "records": records,
            "raw_source_payload": source_payload,
        }
        raw = _raw_bytes(payload)
        raw_version, raw_exists = _put_once(s3, keys["raw"], raw, cycle_id)
        if raw_exists:
            stored = _read_optional(s3, keys["raw"], cycle_id)
            if stored is None:
                raise RuntimeError("cycle raw object disappeared after conditional write")
            raw, raw_version = stored
            payload = _decode_existing_cycle(raw, cycle_id)
            duplicate = True
        payload = _upgrade_payload(payload)
        raw_sha = _sha256(raw)
    else:
        raw, raw_version = existing_raw
        payload = _upgrade_payload(_decode_existing_cycle(raw, cycle_id))
        raw_sha = _sha256(raw)

    parquet = _parquet_bytes(payload)
    parquet_version, parquet_exists = _put_once(s3, keys["parquet"], parquet, cycle_id)
    parquet_sha = _sha256(parquet)
    record_count = int(payload["record_count"])
    unknown_count = int(payload["unknown_occupancy_count"])
    manifest = {
        "source": SOURCE_ID,
        "collection_cycle_id": cycle_id,
        "scheduled_at": payload["scheduled_at"],
        "fetched_at": payload["fetched_at"],
        "record_count": record_count,
        "unknown_occupancy_count": unknown_count,
        "raw_s3_key": keys["raw"],
        "raw_version_id": raw_version,
        "raw_sha256": raw_sha,
        "parquet_s3_key": keys["parquet"],
        "parquet_version_id": parquet_version,
        "parquet_sha256": parquet_sha,
    }
    latest_updated = _publish_latest(s3, keys["latest"], manifest)
    if not duplicate or not parquet_exists:
        _publish_metrics(record_count, unknown_count, collector_name)
    result = {
        "collection_cycle_id": cycle_id,
        "scheduled_at": payload["scheduled_at"],
        "fetched_at": payload["fetched_at"],
        "lot_count": record_count,
        "record_count": record_count,
        "unknown_occupancy_count": unknown_count,
        "archived_record_count": record_count,
        "raw_s3_key": keys["raw"],
        "raw_version_id": raw_version,
        "raw_sha256": raw_sha,
        "parquet_s3_key": keys["parquet"],
        "parquet_version_id": parquet_version,
        "parquet_sha256": parquet_sha,
        "latest_manifest_key": keys["latest"],
        "latest_manifest_updated": latest_updated,
        "duplicate": duplicate and parquet_exists,
    }
    logger.info(
        "GIS cycle archived cycle_id=%s scheduled_at=%s fetched_at=%s lots=%d unknown=%d raw_sha256=%s parquet_sha256=%s",
        cycle_id,
        payload["scheduled_at"],
        payload["fetched_at"],
        record_count,
        unknown_count,
        raw_sha,
        parquet_sha,
    )
    return result
