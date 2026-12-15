import base64
import hashlib
import io
import json
from datetime import UTC, datetime

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from services.public_lots_service.services import s3_occupancy_reader
from services.shared.config import settings
from services.shared.models import LotStatus


class FakeS3:
    def __init__(self, manifest: dict, parquet: bytes):
        self.manifest_data = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
        self.parquet_data = parquet

    def get_object(self, *, Bucket, Key, VersionId=None):
        if Key == "manifests/gis/latest.json":
            data = self.manifest_data
            version = "manifest-version"
        else:
            assert VersionId == "parquet-version"
            data = self.parquet_data
            version = "parquet-version"
        return {
            "Body": io.BytesIO(data),
            "Metadata": {"sha256": hashlib.sha256(data).hexdigest()},
            "VersionId": version,
            "ChecksumSHA256": base64.b64encode(hashlib.sha256(data).digest()).decode(),
        }


def _fixtures() -> tuple[dict, bytes]:
    cycle_id = "e4330d45-43a9-4cda-a97e-499e7aef3f3a"
    scheduled = datetime(2026, 12, 10, 4, 40, tzinfo=UTC)
    fetched = datetime(2026, 12, 10, 4, 40, 2, tzinfo=UTC)
    table = pa.Table.from_pylist(
        [
            {
                "collection_cycle_id": cycle_id,
                "lot_source_id": "123",
                "occupancy_status": "AVAILABLE",
                "observed_at": datetime(2026, 12, 10, 4, 39, tzinfo=UTC),
            },
            {
                "collection_cycle_id": cycle_id,
                "lot_source_id": "456",
                "occupancy_status": "UNKNOWN",
                "observed_at": None,
            },
        ],
        schema=pa.schema(
            [
                ("collection_cycle_id", pa.string()),
                ("lot_source_id", pa.string()),
                ("occupancy_status", pa.string()),
                ("observed_at", pa.timestamp("us", tz="UTC")),
            ]
        ),
    )
    output = io.BytesIO()
    pq.write_table(table, output, compression="zstd")
    parquet = output.getvalue()
    manifest = {
        "source": "tel-aviv-gis-layer-970",
        "collection_cycle_id": cycle_id,
        "scheduled_at": scheduled.isoformat(),
        "fetched_at": fetched.isoformat(),
        "record_count": 2,
        "unknown_occupancy_count": 1,
        "raw_s3_key": f"raw/gis/year=2026/month=12/day=10/collection_cycle_id={cycle_id}.json.gz",
        "raw_version_id": "raw-version",
        "raw_sha256": "0" * 64,
        "parquet_s3_key": f"analytics/gis/year=2026/month=12/day=10/collection_cycle_id={cycle_id}.parquet",
        "parquet_version_id": "parquet-version",
        "parquet_sha256": hashlib.sha256(parquet).hexdigest(),
    }
    return manifest, parquet


def test_reads_only_manifested_parquet_version_and_preserves_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest, parquet = _fixtures()
    monkeypatch.setattr(settings, "S3_DATA_BUCKET", "just4park-data-prod")
    result = s3_occupancy_reader._read_cycle(FakeS3(manifest, parquet))
    assert set(result) == {"tlv_123", "tlv_456"}
    assert result["tlv_123"].status == LotStatus.AVAILABLE
    assert result["tlv_123"].observed_at == datetime(2026, 12, 10, 4, 39, tzinfo=UTC)
    assert result["tlv_456"].status == LotStatus.UNKNOWN
    assert result["tlv_456"].observed_at is None


def test_rejects_parquet_checksum_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    manifest, parquet = _fixtures()
    manifest["parquet_sha256"] = "f" * 64
    monkeypatch.setattr(settings, "S3_DATA_BUCKET", "just4park-data-prod")
    with pytest.raises(RuntimeError, match="checksum"):
        s3_occupancy_reader._read_cycle(FakeS3(manifest, parquet))
