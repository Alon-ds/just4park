"""Import source-backed, unverified GIS tariff observations into the local DB.

Dry-run by default. Add --apply only for the guarded active devloper database.
No effective date or verified status is inferred from GIS status timestamps.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alembic.config import Config
from alembic.script import ScriptDirectory
from scripts.db.database_target_guard import (
    current_git_branch,
    expected_source_revision,
    inspect_compose_postgres,
    migration_target_from_row,
    validate_migration_target,
)
from services.public_lots_service.services.gis_client import GISLotRaw, fetch_layer_970
from services.public_lots_service.services.gis_tariff_normalization import (
    NormalizedGISTariff,
    gis_tariff_source_text,
    normalize_gis_tariff,
)
from services.public_lots_service.services.ingestion import lot_id_for
from services.public_lots_service.services.tariff_repository import (
    upsert_operator,
    upsert_tariff,
)
from services.shared.config import settings
from services.shared.models import ParkingTariff, PublicLot

GIS_LAYER_URL = "https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970"
SOURCE_NAME = "Tel Aviv GIS layer 970"
AHUZOT_OPERATOR = ("ahuzot_hahof", "Ahuzot HaHof", "https://www.ahuzot.co.il")
SPORT_PALACE_OPERATOR = (
    "sport_palace",
    "Heichalei HaSport (Sport Palace)",
    "https://www.sportpalace.co.il",
)
_EXPLICIT_OPERATOR = re.compile(r"חניון\s+בהפעלת\s+חברת\s+היכלי\s+הספורט")

_TARIFF_FIELDS = (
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
    "tariff_notes",
    "source_imported_at",
)


@dataclass(frozen=True)
class SourceObservation:
    """One lot's tariff as published by the GIS layer: the raw lot, the operator, the source
    fields, the normalized tariff and the source text.
    """

    raw: GISLotRaw
    lot_id: str
    operator: tuple[str, str, str]
    fields: dict[str, Any]
    normalized: NormalizedGISTariff
    raw_source_text: str


def _source_fields(raw: GISLotRaw) -> dict[str, Any]:
    """The tariff text and window fields of a GIS lot, as they were published."""
    return {
        "tariff_day_text": raw.tariff_day_text,
        "tariff_day_window": raw.tariff_day_window,
        "tariff_night_text": raw.tariff_night_text,
        "tariff_night_window": raw.tariff_night_window,
        "tariff_daily_text": raw.tariff_daily_text,
        "tariff_daily_window": raw.tariff_daily_window,
        "tariff_monthly_day_text": raw.tariff_monthly_day_text,
        "tariff_monthly_day_window": raw.tariff_monthly_day_window,
        "tariff_monthly_night_text": raw.tariff_monthly_night_text,
        "tariff_monthly_night_window": raw.tariff_monthly_night_window,
        "tariff_notes": raw.tariff_notes,
        "opening_hours": raw.opening_hours,
        "status": raw.status.value,
        "source_imported_at": raw.source_imported_at,
    }


def _operator_for(raw: GISLotRaw) -> tuple[str, str, str]:
    """The operator of a lot: Sport Palace when the notes say so explicitly, otherwise Ahuzot
    HaHof.
    """
    if _EXPLICIT_OPERATOR.search(raw.tariff_notes or ""):
        return SPORT_PALACE_OPERATOR
    return AHUZOT_OPERATOR


def _observations(raw_lots: list[GISLotRaw]) -> list[SourceObservation]:
    """Build the tariff observations of all the GIS lots. A repeated GIS id is an error."""
    observations: list[SourceObservation] = []
    seen_external_ids: set[str] = set()
    for raw in raw_lots:
        if raw.lot_id in seen_external_ids:
            raise ValueError(f"duplicate GIS external ID: {raw.lot_id}")
        seen_external_ids.add(raw.lot_id)
        fields = _source_fields(raw)
        tariff_fields = {key: fields.get(key) for key in _TARIFF_FIELDS}
        raw_text = "\n".join(
            (
                f"gis_external_id={raw.lot_id}",
                f"parking_name={raw.name}",
                f"address={raw.address or ''}",
                gis_tariff_source_text(tariff_fields),
            )
        ).strip()
        observations.append(
            SourceObservation(
                raw=raw,
                lot_id=lot_id_for(raw.lot_id),
                operator=_operator_for(raw),
                fields=fields,
                normalized=normalize_gis_tariff(fields),
                raw_source_text=raw_text,
            )
        )
    return observations


async def _validate_active_target(session: AsyncSession) -> tuple[str, int]:
    """Check that writing is allowed: the database class must be "development", the environment
    dev, not CI, the migrations must have a single head and the database must be at it. Returns
    the revision and the server port, or raises an error.
    """
    if os.environ.get("JUST4PARK_DATABASE_CLASS") != "development":
        raise RuntimeError("refusing tariff import: set JUST4PARK_DATABASE_CLASS=development")
    if settings.ENV != "dev":
        raise RuntimeError("refusing tariff import outside local ENV=dev")
    if os.environ.get("CI", "").lower() == "true":
        raise RuntimeError("refusing local tariff import in CI")

    root = Path(__file__).resolve().parents[2]
    alembic_config = Config(str(root / "alembic.ini"))
    script = ScriptDirectory.from_config(alembic_config)
    if len(script.get_heads()) != 1:
        raise RuntimeError("refusing tariff import with multiple Alembic heads")

    url = make_url(settings.DATABASE_URL)
    compose = inspect_compose_postgres()
    row = (
        await session.execute(
            text(
                """SELECT current_database(), current_user, inet_server_addr()::text,
                          inet_server_port(), role.rolsuper,
                          pg_get_userbyid(database.datdba),
                          (SELECT string_agg(version_num, ',' ORDER BY version_num)
                             FROM alembic_version),
                          current_setting('default_transaction_read_only'),
                          to_regclass('parking_tariffs') IS NOT NULL
                   FROM pg_database AS database
                   JOIN pg_roles AS role ON role.rolname = current_user
                   WHERE database.datname = current_database()"""
            )
        )
    ).one()
    (
        database,
        user,
        server_address,
        server_port,
        is_superuser,
        owner,
        revision,
        read_only,
        tariff_table,
    ) = row
    if read_only != "off":
        raise RuntimeError("refusing tariff import: database default is read-only")
    if not tariff_table:
        raise RuntimeError("refusing tariff import: parking_tariffs table is missing")

    expected_revision = expected_source_revision(root)
    target = migration_target_from_row(
        environment="development",
        url_host=url.host or "",
        url_port=url.port,
        url_database=url.database or "",
        url_username=url.username or "",
        row=(database, user, server_address, server_port, is_superuser, owner, revision),
        known_schema_revisions=frozenset(r.revision for r in script.walk_revisions()),
        compose=compose,
        git_revision=expected_revision,
        git_branch=current_git_branch(root),
    )
    validate_migration_target(
        target,
        repository_root=root,
        expected_revision=expected_revision,
    )
    return str(revision), int(server_port)


async def _run(*, apply: bool, coverage_csv: Path | None) -> None:
    """Fetch the GIS layer, build the observations and, with --apply, write them as unverified
    tariffs of the guarded local database in one transaction. Without --apply it only reports
    (dry run). It prints the counts before and after and can write a coverage CSV.
    """
    raw_lots = await fetch_layer_970()
    if not raw_lots:
        raise RuntimeError("GIS layer 970 returned no rows; no import attempted")
    observations = _observations(raw_lots)

    engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with session_factory() as session:
            revision, server_port = await _validate_active_target(session)
            lots = {
                (row.id, row.source_id): row.id
                for row in (await session.execute(select(PublicLot.id, PublicLot.source_id))).all()
            }
            mismatches = [
                observation.raw.lot_id
                for observation in observations
                if (observation.lot_id, observation.raw.lot_id) not in lots
            ]
            if mismatches:
                raise RuntimeError(
                    "refusing import: GIS external IDs do not exactly match stored source IDs"
                )

            source_rows_before = int(
                await session.scalar(
                    select(func.count())
                    .select_from(ParkingTariff)
                    .where(
                        ParkingTariff.source_name == SOURCE_NAME,
                        ParkingTariff.source_url == GIS_LAYER_URL,
                    )
                )
                or 0
            )
            if apply:
                now = datetime.now(UTC)
                operators = {observation.operator for observation in observations}
                for operator_id, name, website_url in operators:
                    await upsert_operator(
                        session,
                        operator_id=operator_id,
                        name=name,
                        website_url=website_url,
                    )
                for observation in observations:
                    await upsert_tariff(
                        session,
                        lot_id=observation.lot_id,
                        operator_id=observation.operator[0],
                        source_name=SOURCE_NAME,
                        source_url=GIS_LAYER_URL,
                        effective_from=None,
                        effective_until=None,
                        verification_status="unverified",
                        raw_source_text=observation.raw_source_text,
                        rules=list(observation.normalized.rules),
                        discount_conditions=list(observation.normalized.discount_conditions),
                        collected_at=now,
                    )
                await session.commit()
                source_rows_after = int(
                    await session.scalar(
                        select(func.count())
                        .select_from(ParkingTariff)
                        .where(
                            ParkingTariff.source_name == SOURCE_NAME,
                            ParkingTariff.source_url == GIS_LAYER_URL,
                        )
                    )
                    or 0
                )
            else:
                await session.rollback()
                source_rows_after = source_rows_before

            if coverage_csv:
                _write_coverage_csv(coverage_csv, observations)

            normalized_count = sum(
                any(
                    rule["type"]
                    in {"first_hour_increment", "fixed_entry", "hourly_actual_minutes", "daily_max"}
                    for rule in item.normalized.rules
                )
                for item in observations
            )
            print(f"target=just4park:{server_port} alembic={revision}")
            print(
                f"gis_layer_rows={len(observations)} "
                f"exact_identity_matches={len(observations)} stored_public_lots={len(lots)}"
            )
            print(f"source_rows_before={source_rows_before} source_rows_after={source_rows_after}")
            print(f"rows_with_normalized_price_rules={normalized_count}")
            print(
                "parse_status_counts="
                + ",".join(
                    f"{status}:{sum(item.normalized.status == status for item in observations)}"
                    for status in ("parseable", "partial", "ambiguous", "invalid", "missing")
                )
            )
            print(
                f"estimated_calculation_ready={sum(item.normalized.estimated_calculation_ready for item in observations)}"
            )
            print(f"new_source_rows={source_rows_after - source_rows_before}")
            print(f"mode={'apply' if apply else 'dry-run'}")
    finally:
        await engine.dispose()


def _write_coverage_csv(path: Path, observations: list[SourceObservation]) -> None:
    """Write a CSV that shows, for each lot, whether a tariff was published and in which format."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=(
                "lot_id",
                "gis_external_id",
                "parking_name",
                "operator",
                "raw_tariff_available",
                "tariff_format",
                "source_url",
                "parse_status",
                "missing_rules",
                "estimated_calculation_ready",
            ),
            lineterminator="\n",
        )
        writer.writeheader()
        for item in observations:
            raw_available = any(
                isinstance(item.fields.get(key), str) and item.fields[key].strip()
                for key in _TARIFF_FIELDS
                if key != "tariff_notes"
            )
            writer.writerow(
                {
                    "lot_id": item.lot_id,
                    "gis_external_id": item.raw.lot_id,
                    "parking_name": item.raw.name,
                    "operator": item.operator[1],
                    "raw_tariff_available": raw_available,
                    "tariff_format": ",".join(rule["type"] for rule in item.normalized.rules),
                    "source_url": GIS_LAYER_URL,
                    "parse_status": item.normalized.status,
                    "missing_rules": "; ".join(item.normalized.missing_rules),
                    "estimated_calculation_ready": item.normalized.estimated_calculation_ready,
                }
            )


def main() -> None:
    """Command-line entry: dry run by default, `--apply` to write, and an optional `--coverage-csv`
    path.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write unverified GIS evidence to the guarded active devloper database",
    )
    parser.add_argument("--coverage-csv", type=Path)
    args = parser.parse_args()
    asyncio.run(_run(apply=args.apply, coverage_csv=args.coverage_csv))


if __name__ == "__main__":
    main()
