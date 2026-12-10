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


def _feature(lot_id: str, status: str, *, x: float = 34.8, y: float = 32.0) -> dict[str, Any]:
    return {
        "attributes": {
            "code_achoza": lot_id,
            "shem_chenyon": f"Parking {lot_id}",
            "status_chenyon": status,
            "tr_status_chenyon": 1799990000000,
            "mispar_mekomot_bchenyon": 100,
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
        if key in self.objects:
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
        }
        return {"VersionId": self.objects[key]["VersionId"]}

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        item = self.objects[kwargs["Key"]]
        return {
            **item,
            "Body": __import__("io").BytesIO(item["Body"]),
        }


class GISCollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.s3 = FakeS3()
        collector.S3_CLIENT = self.s3
        collector.TRANSPORT = httpx.MockTransport(self._reply)
        collector.GIS_URL = "https://gis.test/layer/970/query"
        collector.S3_BUCKET = "just4park-data-prod"
        self.fetch_count = 0

    def _reply(self, request: httpx.Request) -> httpx.Response:
        self.fetch_count += 1
        return httpx.Response(
            200,
            json={
                "features": [
                    _feature("a", "לא ידוע"),
                    _feature("b", "פנוי"),
                ]
            },
        )

    def test_cycle_identity_is_deterministic_for_the_same_scheduled_instant(self) -> None:
        first = collector.collection_cycle_id("layer-970", "2026-12-10T04:20:00Z")
        equivalent_offset = collector.collection_cycle_id(
            "layer-970", "2026-12-10T06:20:00+02:00"
        )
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
        self.assertEqual(raw["scheduled_at"], "2026-12-10T04:20:00+00:00")
        self.assertEqual(table.num_rows, 2)
        self.assertIn("observed_at", table.column_names)
        self.assertEqual(table.column("status").to_pylist().count("UNKNOWN"), 1)
        self.assertEqual(result["raw_sha256"], hashlib.sha256(self.s3.objects[raw_key]["Body"]).hexdigest())

    def test_retry_after_raw_upload_failure_resumes_same_cycle_without_refetch(self) -> None:
        scheduled = "2026-12-10T04:20:00Z"
        cycle_id = collector.collection_cycle_id("layer-970", scheduled)
        parquet_key = collector.object_keys(cycle_id, scheduled)["parquet"]
        self.s3.fail_key_once = parquet_key

        with self.assertRaisesRegex(RuntimeError, "temporary S3 failure"):
            collector.handler({"scheduled_at": scheduled}, None)
        self.assertEqual(self.fetch_count, 1)
        self.assertEqual(len(self.s3.objects), 1)

        result = collector.handler({"scheduled_at": scheduled}, None)
        self.assertEqual(self.fetch_count, 1)
        self.assertEqual(result["collection_cycle_id"], cycle_id)
        self.assertEqual(len(self.s3.objects), 2)
        self.assertEqual(result["archived_record_count"], 2)

    def test_duplicate_invocation_reuses_archived_cycle_without_duplicate_objects(self) -> None:
        event = {"scheduled_at": "2026-12-10T04:20:00Z"}
        first = collector.handler(event, None)
        fetches = self.fetch_count
        second = collector.handler(event, None)

        self.assertEqual(self.fetch_count, fetches)
        self.assertEqual(len(self.s3.objects), 2)
        self.assertEqual(first["collection_cycle_id"], second["collection_cycle_id"])
        self.assertTrue(second["duplicate"])


if __name__ == "__main__":
    unittest.main()
