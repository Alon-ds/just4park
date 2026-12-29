from sqlalchemy import Column, Index, Integer, MetaData, Table
from sqlalchemy.dialects.postgresql import UUID

from scripts.db.check_schema_compatibility import compare_schema


def _metadata() -> MetaData:
    metadata = MetaData()
    Table(
        "bookings",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("booking_group_id", UUID(as_uuid=True)),
        Index("ix_bookings_booking_group_id", "booking_group_id"),
    )
    return metadata


def test_detects_the_booking_group_regression() -> None:
    report = compare_schema(
        metadata=_metadata(),
        database_revisions=("f5a601b2c3d4",),
        code_heads=("c3d4e5f60718",),
        database_columns={"bookings": {"id"}},
        database_indexes={"bookings": set()},
    )
    assert not report.compatible
    assert report.missing_columns == ["bookings.booking_group_id"]
    assert report.missing_indexes == ["bookings.ix_bookings_booking_group_id"]
    assert "SCHEMA INCOMPATIBLE" in report.lines()


def test_accepts_a_fully_migrated_schema() -> None:
    report = compare_schema(
        metadata=_metadata(),
        database_revisions=("c3d4e5f60718",),
        code_heads=("c3d4e5f60718",),
        database_columns={"bookings": {"id", "booking_group_id"}},
        database_indexes={"bookings": {"ix_bookings_booking_group_id"}},
    )
    assert report.compatible


def test_rejects_revision_drift_and_missing_tables() -> None:
    report = compare_schema(
        metadata=_metadata(),
        database_revisions=(),
        code_heads=("c3d4e5f60718",),
        database_columns={},
        database_indexes={},
    )
    assert not report.compatible and report.missing_tables == ["bookings"]
