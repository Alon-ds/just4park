from datetime import UTC, datetime
from decimal import Decimal

import pytest


def test_availability_semantic_key_normalizes_timezone_and_decimal() -> None:
    from scripts.b14_reconciliation import availability_semantic_key

    first = {
        "listing_id": "listing-a",
        "start_at": datetime(2026, 12, 10, 10, tzinfo=UTC),
        "end_at": datetime(2026, 12, 10, 11, tzinfo=UTC),
        "package_type": "hourly",
        "price": Decimal("20.00"),
    }
    second = {
        **first,
        "start_at": "2026-12-10T12:00:00+02:00",
        "end_at": "2026-12-10T13:00:00+02:00",
        "price": "20.0",
    }

    assert availability_semantic_key(first) == availability_semantic_key(second)


def test_listing_metadata_merge_preserves_disjoint_fields_and_reports_conflicts() -> None:
    from scripts.b14_reconciliation import merge_metadata

    merged, conflicts = merge_metadata(
        {"metadata": {"gate": "remote", "hours": "all-day"}, "vehicle_limits": None},
        {"metadata": {"gate": "local", "height": "2m"}, "vehicle_limits": {"type": "sedan"}},
    )

    assert merged["metadata"] == {"gate": "remote", "hours": "all-day", "height": "2m"}
    assert merged["vehicle_limits"] == {"type": "sedan"}
    assert conflicts == ["metadata.gate"]


def test_availability_mapping_is_idempotent_and_does_not_duplicate_semantic_windows() -> None:
    from scripts.b14_reconciliation import plan_availability

    semantic = {
        "listing_id": "listing-a",
        "start_at": "2026-12-10T10:00:00Z",
        "end_at": "2026-12-10T11:00:00Z",
        "package_type": "hourly",
        "price": "20.00",
    }
    source = [{"id": "source-id", **semantic}]
    target = [{"id": "target-id", **semantic}]

    first = plan_availability(source, target)
    second = plan_availability(source, target)

    assert first == second
    assert first["id_map"] == {"source-id": "target-id"}
    assert first["inserts"] == []


def test_booking_plan_flags_timestamp_conflict_and_active_overlap() -> None:
    from scripts.b14_reconciliation import plan_bookings

    booking = {
        "id": "booking-a",
        "listing_id": "listing-a",
        "driver_id": "user-a",
        "start_at": "2026-12-10T10:00:00Z",
        "end_at": "2026-12-10T11:00:00Z",
        "status": "confirmed",
        "created_at": "2026-12-10T09:00:00Z",
    }
    changed = {**booking, "created_at": "2026-12-10T09:30:00Z"}
    overlapping = {**booking, "id": "booking-b", "start_at": "2026-12-10T10:30:00Z"}

    plan = plan_bookings([booking], [changed, overlapping])

    assert any(item["field"] == "created_at" for item in plan["conflicts"])
    assert plan["overlaps"] == [
        {"axis": "driver_id", "owner_id": "user-a", "booking_ids": ["booking-a", "booking-b"]},
        {"axis": "listing_id", "owner_id": "listing-a", "booking_ids": ["booking-a", "booking-b"]},
    ]


def test_availability_semantic_duplicates_are_reported_as_conflicts() -> None:
    from scripts.b14_reconciliation import plan_availability

    row = {
        "listing_id": "listing-a",
        "start_at": "2026-12-10T10:00:00Z",
        "end_at": "2026-12-10T11:00:00Z",
        "package_type": "hourly",
        "price": "20.00",
    }

    plan = plan_availability([{**row, "id": "a"}, {**row, "id": "b"}], [])

    assert plan["inserts"] == []
    assert len(plan["conflicts"]) == 1


def test_user_planner_never_overwrites_a_different_identity_or_ignores_dependents() -> None:
    from scripts.b14_reconciliation import plan_users

    source = [
        {"id": "new", "email": "new@example.test", "google_sub": "new-sub", "roles": ["driver"]},
        {
            "id": "collision",
            "email": "existing@example.test",
            "google_sub": "other-sub",
            "roles": ["driver"],
        },
        {
            "id": "dependent",
            "email": "dependent@example.test",
            "google_sub": "dependent-sub",
            "roles": ["driver"],
        },
    ]
    target = [
        {
            "id": "existing",
            "email": "existing@example.test",
            "google_sub": "existing-sub",
            "roles": ["driver"],
        }
    ]

    plan = plan_users(
        source,
        target,
        source_dependents={"dependent": {"saved_locations": 1}},
    )

    assert [row["id"] for row in plan["inserts"]] == ["new"]
    assert {item["reason"] for item in plan["conflicts"]} == {
        "unique_identity_conflict",
        "dependent_records_require_explicit_plan",
    }


def test_apply_plan_refuses_any_conflict_before_opening_a_transaction() -> None:
    from scripts.b14_reconciliation import apply_plan

    class NoWriteConnection:
        def begin(self):
            raise AssertionError("a conflicted plan must not open a write transaction")

    async def reject_target(_connection):
        raise AssertionError("a conflicted plan must be refused before target validation")

    import asyncio

    with pytest.raises(ValueError, match="unresolved conflicts"):
        asyncio.run(
            apply_plan(
                NoWriteConnection(),
                {"conflicts": [{"reason": "owner_decision_required"}], "write_allowed": False},
                validate_isolated_target=reject_target,
            )
        )


def test_b14_target_validator_rejects_shared_rds_before_connecting() -> None:
    from scripts.b14_reconciliation import b14_target_validator

    with pytest.raises(ValueError, match="B14 loopback target"):
        b14_target_validator(
            "postgresql+asyncpg://just4park_app@just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com:5432/just4park",
            "/workspace/just4park",
        )


def test_audit_report_is_private_non_overwriting_and_scrubs_user_secrets(tmp_path) -> None:
    import json

    from scripts.b14_reconciliation import write_audit_report

    destination = tmp_path / "audit.json"
    plan = {
        "users": {
            "inserts": [
                {
                    "id": "user-id",
                    "email": "private@example.test",
                    "google_sub": "private-subject",
                    "hashed_password": "must-not-write",
                    "roles": ["driver"],
                }
            ]
        },
        "conflicts": [],
    }
    write_audit_report(plan, destination)

    assert destination.stat().st_mode & 0o777 == 0o600
    report = json.loads(destination.read_text())
    rendered = json.dumps(report)
    assert "private@example.test" not in rendered
    assert "private-subject" not in rendered
    assert "must-not-write" not in rendered
    with pytest.raises(FileExistsError):
        write_audit_report(plan, destination)
