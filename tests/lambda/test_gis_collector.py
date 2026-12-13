import base64
import gzip
import hashlib
import importlib
import json
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pyarrow.parquet as pq

HANDLER_DIR = Path(__file__).parents[2] / "lambda" / "gis_collector"
sys.path.insert(0, str(HANDLER_DIR))
collector = importlib.import_module("handler")


def _feature(
    lot_id: str,
    status: str,
    *,
    x: float = 34.8,
    y: float = 32.0,
    observed_at_ms: int = 1790000000000,
) -> dict[str, Any]:
    return {
        "attributes": {
            "code_achoza": lot_id,
            "shem_chenyon": f"Parking {lot_id}",
            "status_chenyon": status,
            "tr_status_chenyon": observed_at_ms,
            "mispar_mekomot_bchenyon": 100,
            "taarif_yom": "20 NIS per hour",
            "chalon_taarif_yom": "ימים א-ה 07:00-16:00",
            "taarif_layla": "12 NIS per hour",
            "chalon_zman_taarif_layla": "ימים א-ה 16:00-07:00",
            "taarif_yomi": "40 NIS daily",
            "chalon_zman_taarif_yomi": "24 hours",
            "taarif_yom_manuy_chodshi": "300 NIS monthly day",
            "chalon_zman_yom_taarif_yomi": "weekdays",
            "taarif_layla_manuy_chodshi": "150 NIS monthly night",
            "chalon_zman_layal_taarif_yomi": "nights",
            "hearot_taarif": "Check signs",
            "date_import": "2026-12-10T14:00:00Z",
            "chalon_zman_chenyon_patoach": "24/7",
            "ktovet": "Tariff street 1",
        },
        "geometry": {"x": x, "y": y},
    }


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[str, dict[str, Any]] = {}
        self.fail_key_once: str | None = None

    def put_object(self, **kwargs: Any) -> dict[str, str]:
        key = kwargs["Key"]
        if self.fail_key_once == key:
            self.fail_key_once = None
            raise RuntimeError("temporary S3 failure")
        existing = self.objects.get(key)
        if existing and kwargs.get("IfMatch") == existing["ETag"]:
            pass
        elif existing or kwargs.get("IfMatch"):
            from botocore.exceptions import ClientError

            raise ClientError(
                {"Error": {"Code": "PreconditionFailed", "Message": "already exists"}},
                "PutObject",
            )
        body = kwargs["Body"]
        sha = hashlib.sha256(body).digest()
        assert kwargs["ChecksumSHA256"] == base64.b64encode(sha).decode("ascii")
        self.objects[key] = {
            "Body": body,
            "Metadata": kwargs["Metadata"],
            "VersionId": f"version-{len(self.objects) + 1}",
            "ETag": f'"{hashlib.md5(body).hexdigest()}"',
        }
        return {
            "VersionId": self.objects[key]["VersionId"],
            "ETag": self.objects[key]["ETag"],
        }

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        try:
            item = self.objects[kwargs["Key"]]
        except KeyError as exc:
            from botocore.exceptions import ClientError

            raise ClientError(
                {
                    "Error": {"Code": "NoSuchKey", "Message": "missing"},
                    "ResponseMetadata": {"HTTPStatusCode": 404},
                },
                "GetObject",
            ) from exc
        return {
            **item,
            "Body": __import__("io").BytesIO(item["Body"]),
            "ChecksumSHA256": base64.b64encode(hashlib.sha256(item["Body"]).digest()).decode(
                "ascii"
            ),
        }


class GISCollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.s3 = FakeS3()
        collector.S3_CLIENT = self.s3
        collector.TRANSPORT = httpx.MockTransport(self._reply)
        collector.GIS_URL = "https://gis.test/layer/970/query"
        collector.S3_BUCKET = "just4park-data-prod"
        collector._publish_metrics = lambda _records, _unknown, _name: None
        self.fetch_count = 0

    def _reply(self, request: httpx.Request) -> httpx.Response:
        self.fetch_count += 1
        return httpx.Response(
            200,
            json={
                "features": [
                    _feature("a", "לא ידוע"),
                    _feature("b", "פנוי", observed_at_ms=1799990000000),
                ]
            },
        )

    def test_cycle_identity_is_deterministic_for_the_same_scheduled_instant(self) -> None:
        first = collector.collection_cycle_id("layer-970", "2026-12-10T04:20:00Z")
        equivalent_offset = collector.collection_cycle_id("layer-970", "2026-12-10T06:20:00+02:00")
        self.assertEqual(first, equivalent_offset)
        self.assertNotEqual(
            first, collector.collection_cycle_id("layer-970", "2026-12-10T04:30:00Z")
        )

    def test_collector_archives_raw_and_normalized_parquet_with_unknown_preserved(self) -> None:
        scheduled = "2026-12-10T04:20:00Z"
        result = collector.handler({"scheduled_at": scheduled}, None)
        raw_key = result["raw_s3_key"]
        parquet_key = result["parquet_s3_key"]
        raw = json.loads(gzip.decompress(self.s3.objects[raw_key]["Body"]))
        table = pq.read_table(__import__("io").BytesIO(self.s3.objects[parquet_key]["Body"]))

        self.assertEqual(result["record_count"], 2)
        self.assertEqual(result["archived_record_count"], 2)
        self.assertEqual(result["unknown_occupancy_count"], 2)
        self.assertEqual(raw["scheduled_at"], "2026-12-10T04:20:00.000000+00:00")
        self.assertEqual(raw["schema_version"], 2)
        self.assertEqual(
            raw["raw_source_payload"]["features"][0]["attributes"]["taarif_yom"], "20 NIS per hour"
        )
        self.assertEqual(table.num_rows, 2)
        self.assertIn("observed_at", table.column_names)
        self.assertEqual(table.column("schema_version").to_pylist(), [2, 2])
        self.assertEqual(table.column("tariff_day_text").to_pylist(), ["20 NIS per hour"] * 2)
        self.assertEqual(
            table.column("tariff_day_window").to_pylist(), ["ימים א-ה 07:00-16:00"] * 2
        )
        self.assertEqual(
            table.column("tariff_monthly_night_text").to_pylist(), ["150 NIS monthly night"] * 2
        )
        self.assertEqual(table.column("tariff_notes").to_pylist(), ["Check signs"] * 2)
        self.assertEqual(
            table.column("source_imported_at").to_pylist(), ["2026-12-10T14:00:00Z"] * 2
        )
        self.assertEqual(table.column("status").to_pylist().count("UNKNOWN"), 1)
        self.assertEqual(table.column("occupancy_status").to_pylist().count("UNKNOWN"), 2)
        self.assertEqual(
            result["raw_sha256"], hashlib.sha256(self.s3.objects[raw_key]["Body"]).hexdigest()
        )
        latest = json.loads(self.s3.objects[result["latest_manifest_key"]]["Body"])
        self.assertEqual(latest["collection_cycle_id"], result["collection_cycle_id"])
        self.assertEqual(latest["record_count"], 2)
        self.assertEqual(latest["parquet_version_id"], result["parquet_version_id"])

    def test_validation_prefix_isolated_and_latest_never_regresses(self) -> None:
        new_event = {
            "scheduled_at": "2026-12-10T04:30:00Z",
            "archive_prefix": "validation",
        }
        older_event = {
            "scheduled_at": "2026-12-10T04:20:00Z",
            "archive_prefix": "validation",
        }
        latest_result = collector.handler(new_event, None)
        old_result = collector.handler(older_event, None)

        self.assertTrue(latest_result["raw_s3_key"].startswith("validation/raw/gis/"))
        self.assertTrue(latest_result["parquet_s3_key"].startswith("validation/analytics/gis-v2/"))
        self.assertEqual(
            latest_result["latest_manifest_key"],
            "validation/manifests/gis/latest.json",
        )
        self.assertFalse(old_result["latest_manifest_updated"])
        latest = json.loads(self.s3.objects["validation/manifests/gis/latest.json"]["Body"])
        self.assertEqual(latest["collection_cycle_id"], latest_result["collection_cycle_id"])
        self.assertFalse(
            any(
                key.startswith(
                    ("raw/gis/", "analytics/gis/", "analytics/gis-v2/", "manifests/gis/")
                )
                for key in self.s3.objects
            )
        )

    def test_retry_after_raw_upload_failure_resumes_same_cycle_without_refetch(self) -> None:
        scheduled = "2026-12-10T04:20:00Z"
        cycle_id = collector.collection_cycle_id(collector.SOURCE_ID, scheduled)
        parquet_key = collector.object_keys(cycle_id, scheduled)["parquet"]
        self.s3.fail_key_once = parquet_key

        with self.assertRaisesRegex(RuntimeError, "temporary S3 failure"):
            collector.handler({"scheduled_at": scheduled}, None)
        self.assertEqual(self.fetch_count, 1)
        self.assertEqual(len(self.s3.objects), 1)

        result = collector.handler({"scheduled_at": scheduled}, None)
        self.assertEqual(self.fetch_count, 1)
        self.assertEqual(result["collection_cycle_id"], cycle_id)
        self.assertEqual(len(self.s3.objects), 3)
        self.assertEqual(result["archived_record_count"], 2)

    def test_duplicate_invocation_reuses_archived_cycle_without_duplicate_objects(self) -> None:
        event = {"scheduled_at": "2026-12-10T04:20:00Z"}
        first = collector.handler(event, None)
        fetches = self.fetch_count
        second = collector.handler(event, None)

        self.assertEqual(self.fetch_count, fetches)
        self.assertEqual(len(self.s3.objects), 3)
        self.assertEqual(first["collection_cycle_id"], second["collection_cycle_id"])
        self.assertTrue(second["duplicate"])

    def test_redirected_maintenance_response_is_not_archived_as_empty_data(self) -> None:
        collector.TRANSPORT = httpx.MockTransport(
            lambda _request: httpx.Response(
                302, headers={"Location": "https://gis.test/maintenance"}
            )
        )
        with self.assertRaises(httpx.HTTPStatusError):
            collector.handler({"scheduled_at": "2026-12-10T04:20:00Z"}, None)
        self.assertEqual(self.s3.objects, {})

    def test_malformed_provider_response_is_rejected_without_archiving(self) -> None:
        collector.TRANSPORT = httpx.MockTransport(
            lambda _request: httpx.Response(200, json=[{"not": "an ArcGIS response"}])
        )
        with self.assertRaisesRegex(ValueError, "root must be a JSON object"):
            collector.handler({"scheduled_at": "2026-12-10T04:20:00Z"}, None)
        self.assertEqual(self.s3.objects, {})

    def test_old_raw_cycle_recovers_full_tariffs_to_new_versioned_parquet(self) -> None:
        scheduled = "2026-12-10T04:20:00Z"
        cycle_id = collector.collection_cycle_id(collector.SOURCE_ID, scheduled)
        keys = collector.object_keys(cycle_id, scheduled)
        fetched = datetime(2026, 12, 10, 4, 21, tzinfo=UTC)
        feature = _feature("recover-me", "פנוי")
        current_record = collector._normalize_feature(feature, fetched)
        assert current_record is not None
        old_record = {
            key: value
            for key, value in current_record.items()
            if key
            not in {
                "tariff_day_text",
                "tariff_day_window",
                "tariff_night_text",
                "tariff_night_window",
                "tariff_daily_text",
                "tariff_daily_window",
                "tariff_monthly_day_text",
                "tariff_monthly_day_window",
                "tariff_monthly_night_text",
                "tariff_monthly_night_window",
            }
        }
        payload = {
            "source": collector.SOURCE_ID,
            "collection_cycle_id": cycle_id,
            "scheduled_at": collector._scheduled_at({"scheduled_at": scheduled}).isoformat(
                timespec="microseconds"
            ),
            "fetched_at": fetched.isoformat(timespec="microseconds"),
            "source_feature_count": 1,
            "record_count": 1,
            "unknown_occupancy_count": 0,
            "records": [old_record],
            "raw_source_payload": {"features": [feature]},
        }
        raw = collector._raw_bytes(payload)
        self.s3.objects[keys["raw"]] = {
            "Body": raw,
            "Metadata": {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "collection-cycle-id": cycle_id,
            },
            "VersionId": "legacy-raw-v1",
            "ETag": '"legacy-raw-etag"',
        }

        result = collector.handler({"scheduled_at": scheduled}, None)
        table = pq.read_table(
            __import__("io").BytesIO(self.s3.objects[result["parquet_s3_key"]]["Body"])
        )
        self.assertEqual(result["raw_version_id"], "legacy-raw-v1")
        self.assertIn("analytics/gis-v2/", result["parquet_s3_key"])
        self.assertEqual(table.column("tariff_day_text").to_pylist(), ["20 NIS per hour"])
        self.assertEqual(
            table.column("tariff_monthly_night_text").to_pylist(), ["150 NIS monthly night"]
        )
        self.assertEqual(
            table.column("observed_at").to_pylist()[0],
            datetime.fromisoformat(current_record["observed_at"]),
        )

        # Reprocessing the same source cycle is idempotent and does not add object versions.
        object_count = len(self.s3.objects)
        repeated = collector.handler({"scheduled_at": scheduled}, None)
        self.assertEqual(len(self.s3.objects), object_count)
        self.assertEqual(repeated["parquet_sha256"], result["parquet_sha256"])

    def test_legacy_normalized_raw_without_original_payload_keeps_existing_tariff_text(
        self,
    ) -> None:
        payload = {
            "fetched_at": "2026-12-10T07:05:39+00:00",
            "records": [
                {
                    "lot_id": "legacy-1",
                    "tariff_day_text": "20 NIS/hour",
                    "tariff_day_window": "Sun-Thu",
                }
            ],
        }
        upgraded = collector._upgrade_payload(payload)
        self.assertEqual(upgraded["schema_version"], 2)
        self.assertEqual(upgraded["records"][0]["tariff_day_text"], "20 NIS/hour")
        self.assertEqual(upgraded["records"][0]["tariff_day_window"], "Sun-Thu")

    def test_three_consecutive_ten_minute_cycles_archive_once_each(self) -> None:
        scheduled_times = [
            "2026-12-10T04:20:00Z",
            "2026-12-10T04:30:00Z",
            "2026-12-10T04:40:00Z",
        ]
        first_pass = [
            collector.handler({"scheduled_at": scheduled_at}, None)
            for scheduled_at in scheduled_times
        ]
        self.assertEqual(len(self.s3.objects), 7)
        self.assertEqual([item["record_count"] for item in first_pass], [2, 2, 2])
        self.assertEqual(len({item["collection_cycle_id"] for item in first_pass}), 3)

        fetches = self.fetch_count
        retries = [
            collector.handler({"scheduled_at": scheduled_at}, None)
            for scheduled_at in scheduled_times
        ]
        self.assertEqual(self.fetch_count, fetches)
        self.assertEqual(len(self.s3.objects), 7)
        self.assertTrue(all(item["duplicate"] for item in retries))


if __name__ == "__main__":
    unittest.main()
