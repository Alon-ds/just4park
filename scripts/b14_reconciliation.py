"""Deterministic, dry-run-first reconciliation planning for Phase B14."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import make_url

AVAILABILITY_NAMESPACE = uuid.UUID("c232a98f-1c91-4c21-99e9-b59f0f065ab3")
ACTIVE_BOOKING_STATUSES = frozenset({"held", "confirmed", "in_use"})


def b14_target_validator(target_url: str, repository_root: str | Path) -> Any:
    """Return a validator for the exact B14 loopback databases; reject RDS up front."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from scripts.database_target_guard import (
        RDS_B14_INTEGRATION_TEST,
        RDS_B14_MIGRATION_REHEARSAL,
        current_git_branch,
        expected_source_revision,
        inspect_compose_postgres,
        migration_target_from_row,
        validate_migration_target,
    )

    url = make_url(target_url)
    profiles = (RDS_B14_MIGRATION_REHEARSAL, RDS_B14_INTEGRATION_TEST)
    profile = next(
        (
            value
            for value in profiles
            if url.database == value[1] and url.username == value[2] and url.port == value[4]
        ),
        None,
    )
    if profile is None or url.host != "127.0.0.1" or url.password is not None:
        raise ValueError("reconciliation writes require an exact password-file B14 loopback target")
    root = Path(repository_root).resolve()

    async def validate(connection: Any) -> None:
        has_revision = (
            await connection.execute(text("SELECT to_regclass('public.alembic_version')"))
        ).scalar_one()
        revision_sql = (
            "(SELECT string_agg(version_num, ',' ORDER BY version_num) FROM alembic_version)"
            if has_revision
            else "NULL"
        )
        row = (
            await connection.execute(
                text(
                    "SELECT current_database(), current_user, inet_server_addr()::text, "
                    "inet_server_port(), role.rolsuper, pg_get_userbyid(db.datdba), "
                    f"{revision_sql} FROM pg_database db "
                    "JOIN pg_roles role ON role.rolname=current_user "
                    "WHERE db.datname=current_database()"
                )
            )
        ).one()
        config = Config(str(root / "alembic.ini"))
        revisions = frozenset(
            revision.revision for revision in ScriptDirectory.from_config(config).walk_revisions()
        )
        expected = expected_source_revision(root)
        target = migration_target_from_row(
            environment="rds_migration_rehearsal",
            url_host=url.host or "",
            url_port=url.port,
            url_database=url.database or "",
            url_username=url.username or "",
            row=row,
            known_schema_revisions=revisions,
            compose=inspect_compose_postgres(profile[3]),
            git_revision=expected,
            git_branch=current_git_branch(root),
        )
        validate_migration_target(
            target,
            repository_root=root,
            expected_revision=expected,
        )

    return validate


def _utc_iso(value: datetime | str) -> str:
    stamp = (
        value
        if isinstance(value, datetime)
        else datetime.fromisoformat(value.replace("Z", "+00:00"))
    )
    if stamp.tzinfo is None:
        raise ValueError("availability and booking timestamps must include a timezone")
    return stamp.astimezone(UTC).isoformat(timespec="microseconds")


def availability_semantic_key(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    """Return normalized business identity, excluding the surrogate ID."""
    try:
        price = Decimal(str(row["price"]))
    except (InvalidOperation, KeyError) as exc:
        raise ValueError("availability price is missing or invalid") from exc
    if not price.is_finite():
        raise ValueError("availability price must be finite")
    price_text = "0" if price == 0 else format(price.normalize(), "f")
    return (
        str(row["listing_id"]),
        _utc_iso(row["start_at"]),
        _utc_iso(row["end_at"]),
        str(row["package_type"]),
        price_text,
    )


def _merge_value(target: Any, source: Any, path: str, conflicts: list[str]) -> Any:
    if target is None:
        return source
    if source is None or target == source:
        return target
    if isinstance(target, dict) and isinstance(source, dict):
        merged = dict(target)
        for key in sorted(source):
            child_path = f"{path}.{key}" if path else str(key)
            if key in target:
                merged[key] = _merge_value(target[key], source[key], child_path, conflicts)
            else:
                merged[key] = source[key]
        return merged
    conflicts.append(path)
    return target


def merge_metadata(
    target: dict[str, Any], source: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Fill target nulls and union disjoint JSON keys; keep conflicting target values unchanged."""
    conflicts: list[str] = []
    merged: dict[str, Any] = {}
    for field in sorted(set(target) | set(source)):
        merged[field] = _merge_value(target.get(field), source.get(field), field, conflicts)
    return merged, sorted(set(conflicts))


def plan_users(
    source: list[dict[str, Any]],
    target: list[dict[str, Any]],
    *,
    source_dependents: dict[str, dict[str, int]] | None = None,
) -> dict[str, Any]:
    """Plan safe inserts without overwriting identity or authentication fields."""
    source_dependents = source_dependents or {}
    target_by_id = {str(row["id"]): row for row in target}
    target_email = {str(row["email"]).casefold(): str(row["id"]) for row in target}
    target_google = {str(row["google_sub"]): str(row["id"]) for row in target}
    source_by_id = {str(row["id"]): row for row in source}
    conflicts: list[dict[str, str]] = []
    inserts: list[dict[str, Any]] = []
    for ident in sorted(source_by_id):
        row = source_by_id[ident]
        if ident in target_by_id:
            existing = target_by_id[ident]
            for field in ("email", "google_sub", "roles", "routine_consent", "created_at"):
                if row.get(field) != existing.get(field):
                    conflicts.append(
                        {"id": ident, "field": field, "reason": "identity_record_mismatch"}
                    )
            continue
        email_owner = target_email.get(str(row["email"]).casefold())
        google_owner = target_google.get(str(row["google_sub"]))
        if email_owner or google_owner:
            conflicts.append(
                {"id": ident, "field": "email_or_google_sub", "reason": "unique_identity_conflict"}
            )
            continue
        dependents = source_dependents.get(ident, {})
        if any(int(count) for count in dependents.values()):
            conflicts.append(
                {
                    "id": ident,
                    "field": "dependent_records",
                    "reason": "dependent_records_require_explicit_plan",
                }
            )
            continue
        inserts.append(dict(row))
    return {
        "inserts": inserts,
        "conflicts": sorted(conflicts, key=lambda item: (item["id"], item["field"])),
    }


def plan_listings(source: list[dict[str, Any]], target: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep target listing values, fill empty values and union disjoint JSON fields."""
    source_by_id = {str(row["id"]): row for row in source}
    target_by_id = {str(row["id"]): row for row in target}
    inserts: list[dict[str, Any]] = []
    updates: list[dict[str, Any]] = []
    conflicts: list[dict[str, str]] = []
    for ident in sorted(source_by_id):
        source_row = source_by_id[ident]
        if ident not in target_by_id:
            inserts.append(dict(source_row))
            continue
        target_row = target_by_id[ident]
        merged, fields = merge_metadata(target_row, source_row)
        conflicts.extend(
            {"id": ident, "field": field, "reason": "listing_value_conflict"} for field in fields
        )
        safe_updates = {
            field: value for field, value in merged.items() if target_row.get(field) != value
        }
        if safe_updates:
            updates.append({"id": ident, "values": safe_updates})
    return {
        "inserts": inserts,
        "updates": updates,
        "conflicts": sorted(conflicts, key=lambda item: (item["id"], item["field"])),
    }


def plan_availability(source: list[dict[str, Any]], target: list[dict[str, Any]]) -> dict[str, Any]:
    """Map equal windows to target IDs and assign stable UUIDv5 IDs to missing windows."""
    conflicts: list[dict[str, Any]] = []
    source_by_key: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = {}
    target_by_key: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = {}
    for row in source:
        source_by_key.setdefault(availability_semantic_key(row), []).append(row)
    for row in target:
        target_by_key.setdefault(availability_semantic_key(row), []).append(row)
    for side, mapping in (("source", source_by_key), ("target", target_by_key)):
        for key, rows in mapping.items():
            if len(rows) > 1:
                conflicts.append(
                    {"side": side, "semantic_key": list(key), "reason": "duplicate_semantic_window"}
                )

    id_map: dict[str, str] = {}
    inserts: list[dict[str, Any]] = []
    duplicated = {tuple(item["semantic_key"]) for item in conflicts}
    for key in sorted(source_by_key):
        if key in duplicated:
            continue
        source_row = source_by_key[key][0]
        target_rows = target_by_key.get(key, [])
        stable_id = (
            str(target_rows[0]["id"])
            if target_rows
            else str(uuid.uuid5(AVAILABILITY_NAMESPACE, json.dumps(key, separators=(",", ":"))))
        )
        id_map[str(source_row["id"])] = stable_id
        if not target_rows:
            row = dict(source_row)
            row["id"] = stable_id
            inserts.append(row)
    return {"id_map": dict(sorted(id_map.items())), "inserts": inserts, "conflicts": conflicts}


def plan_bookings(source: list[dict[str, Any]], target: list[dict[str, Any]]) -> dict[str, Any]:
    """Find immutable booking record conflicts and active half-open interval overlaps."""
    source_by_id = {str(row["id"]): row for row in source}
    target_by_id = {str(row["id"]): row for row in target}
    conflicts: list[dict[str, Any]] = []
    inserts: list[dict[str, Any]] = []
    for ident in sorted(set(source_by_id) & set(target_by_id)):
        left, right = source_by_id[ident], target_by_id[ident]
        for field in sorted(set(left) | set(right)):
            if left.get(field) != right.get(field):
                conflicts.append({"id": ident, "field": field, "reason": "booking_field_mismatch"})
    for ident in sorted(set(source_by_id) - set(target_by_id)):
        inserts.append(dict(source_by_id[ident]))

    combined = {**source_by_id, **target_by_id}
    active = [
        row
        for row in combined.values()
        if str(row.get("status", "")).lower() in ACTIVE_BOOKING_STATUSES
    ]
    overlaps: list[dict[str, Any]] = []
    for axis in ("listing_id", "driver_id"):
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in active:
            grouped.setdefault(str(row[axis]), []).append(row)
        for owner, rows in grouped.items():
            ordered = sorted(rows, key=lambda row: _utc_iso(row["start_at"]))
            for index, left in enumerate(ordered):
                left_start, left_end = _utc_iso(left["start_at"]), _utc_iso(left["end_at"])
                for right in ordered[index + 1 :]:
                    right_start, right_end = _utc_iso(right["start_at"]), _utc_iso(right["end_at"])
                    if right_start >= left_end:
                        break
                    if max(left_start, right_start) < min(left_end, right_end):
                        item = {
                            "axis": axis,
                            "owner_id": owner,
                            "booking_ids": sorted([str(left["id"]), str(right["id"])]),
                        }
                        if item not in overlaps:
                            overlaps.append(item)
    return {
        "inserts": inserts,
        "conflicts": sorted(conflicts, key=lambda item: (item["id"], item["field"])),
        "overlaps": sorted(
            overlaps, key=lambda item: (item["axis"], item["owner_id"], item["booking_ids"])
        ),
    }


def build_plan(source: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """Build a deterministic candidate plan; callers must refuse to write on any conflict."""
    users = plan_users(
        source.get("users", []),
        target.get("users", []),
        source_dependents=source.get("user_dependents", {}),
    )
    listings = plan_listings(source.get("listings", []), target.get("listings", []))
    availability = plan_availability(
        source.get("availability_windows", []), target.get("availability_windows", [])
    )
    bookings = plan_bookings(source.get("bookings", []), target.get("bookings", []))
    conflicts = (
        users["conflicts"]
        + listings["conflicts"]
        + availability["conflicts"]
        + bookings["conflicts"]
        + [
            {"field": "booking_calendar", "reason": "active_booking_overlap", **item}
            for item in bookings["overlaps"]
        ]
    )
    return {
        "users": users,
        "listings": listings,
        "availability": availability,
        "bookings": bookings,
        "conflicts": sorted(conflicts, key=lambda item: json.dumps(item, sort_keys=True)),
        "write_allowed": not conflicts,
    }


def write_audit_report(plan: dict[str, Any], destination: str | Path) -> Path:
    """Create a mode-600 JSON audit artifact without user authentication fields."""
    path = Path(destination)
    if path.exists():
        raise FileExistsError(f"audit report already exists: {path}")
    safe = json.loads(json.dumps(plan, default=str))

    def scrub_users(section: dict[str, Any]) -> None:
        for row in section.get("inserts", []):
            for field in ("email", "google_sub", "password", "hashed_password", "auth_data"):
                row.pop(field, None)

    scrub_users(safe.get("users", {}))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = path.open("x", encoding="utf-8")
    try:
        path.chmod(0o600)
        json.dump(safe, fd, indent=2, sort_keys=True)
        fd.write("\n")
    finally:
        fd.close()
    return path


def _sql_value(field: str, value: Any) -> Any:
    if value is None:
        return None
    if field in {"id", "host_id", "listing_id", "driver_id", "quote_id"}:
        return uuid.UUID(str(value))
    if field in {"start_at", "end_at", "created_at"} and isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    if field in {"vehicle_limits", "metadata"} and isinstance(value, dict | list):
        return json.dumps(value, separators=(",", ":"))
    return value


async def apply_plan(
    connection: Any, plan: dict[str, Any], *, validate_isolated_target: Any
) -> None:
    """Apply only a conflict-free plan in one serializable transaction.

    The required callback must validate the exact B14 Compose database target before
    any transaction or mutation starts. This function intentionally has no RDS path.
    """
    if not plan.get("write_allowed") or plan.get("conflicts"):
        raise ValueError("refusing to apply a plan with unresolved conflicts")
    if getattr(connection, "in_transaction", lambda: False)():
        raise ValueError("apply_plan requires a fresh connection with no active transaction")
    async with connection.begin():
        await connection.execute(text("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE"))
        validation = validate_isolated_target(connection)
        if hasattr(validation, "__await__"):
            await validation
        await connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtext('just4park:phase-b14-reconciliation'))")
        )
        for row in plan.get("users", {}).get("inserts", []):
            fields = ("id", "email", "google_sub", "roles", "routine_consent", "created_at")
            params = {field: _sql_value(field, row.get(field)) for field in fields}
            await connection.execute(
                text(
                    "INSERT INTO public.users (id,email,google_sub,roles,routine_consent,created_at) "
                    "VALUES (:id,:email,:google_sub,:roles,:routine_consent,:created_at) "
                    "ON CONFLICT DO NOTHING"
                ),
                params,
            )
        for row in plan.get("listings", {}).get("inserts", []):
            fields = (
                "id",
                "host_id",
                "lat",
                "lon",
                "city",
                "access_type",
                "state",
                "vehicle_limits",
                "parking_right_type",
                "rental_eligibility",
                "metadata",
                "access_instructions",
            )
            params = {field: _sql_value(field, row.get(field)) for field in fields}
            await connection.execute(
                text(
                    "INSERT INTO public.listings "
                    "(id,host_id,lat,lon,city,access_type,state,vehicle_limits,parking_right_type,"
                    "rental_eligibility,metadata,access_instructions) "
                    "VALUES (:id,:host_id,:lat,:lon,:city,:access_type,:state,"
                    "CAST(:vehicle_limits AS json),:parking_right_type,:rental_eligibility,"
                    "CAST(:metadata AS jsonb),:access_instructions) ON CONFLICT DO NOTHING"
                ),
                params,
            )
        for update in plan.get("listings", {}).get("updates", []):
            setters: list[str] = []
            params: dict[str, Any] = {"id": _sql_value("id", update["id"])}
            for index, (field, value) in enumerate(sorted(update["values"].items())):
                if field not in {
                    "lat",
                    "lon",
                    "city",
                    "access_type",
                    "state",
                    "vehicle_limits",
                    "parking_right_type",
                    "rental_eligibility",
                    "metadata",
                    "access_instructions",
                }:
                    raise ValueError(f"listing update contains an unapproved field: {field}")
                bind = f"value_{index}"
                if field in {"vehicle_limits", "metadata"} and isinstance(value, dict | list):
                    params[bind] = json.dumps(value, separators=(",", ":"))
                    cast = "json" if field == "vehicle_limits" else "jsonb"
                    setters.append(f'"{field}" = CAST(:{bind} AS {cast})')
                else:
                    params[bind] = value
                    setters.append(f'"{field}" = :{bind}')
            if setters:
                await connection.execute(
                    text(f"UPDATE public.listings SET {', '.join(setters)} WHERE id = :id"), params
                )
        for row in plan.get("availability", {}).get("inserts", []):
            fields = ("id", "listing_id", "start_at", "end_at", "package_type", "price")
            params = {field: _sql_value(field, row.get(field)) for field in fields}
            await connection.execute(
                text(
                    "INSERT INTO public.availability_windows "
                    "(id,listing_id,start_at,end_at,package_type,price) "
                    "VALUES (:id,:listing_id,:start_at,:end_at,:package_type,:price) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                params,
            )
        for row in plan.get("bookings", {}).get("inserts", []):
            fields = (
                "id",
                "listing_id",
                "driver_id",
                "start_at",
                "end_at",
                "status",
                "idempotency_key",
                "quote_id",
                "created_at",
            )
            params = {field: _sql_value(field, row.get(field)) for field in fields}
            await connection.execute(
                text(
                    "INSERT INTO public.bookings "
                    "(id,listing_id,driver_id,start_at,end_at,status,idempotency_key,quote_id,created_at) "
                    "VALUES (:id,:listing_id,:driver_id,:start_at,:end_at,:status,:idempotency_key,"
                    ":quote_id,:created_at) ON CONFLICT (id) DO NOTHING"
                ),
                params,
            )
