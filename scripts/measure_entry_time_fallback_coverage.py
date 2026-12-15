"""Measure entry-time fallback against a frozen, read-only lot/tariff inventory."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import json
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from services.public_lots_service.services.canonical_identity import (
    APPROVED_CANONICAL_LOT_ALIASES,
)
from services.public_lots_service.services.pricing import (
    PriceCalculation,
    Tariff,
    calculate_price,
)
from services.public_lots_service.services.tariff_repository import resolve_tariffs_for_stays
from services.shared.config import settings
from services.shared.models.public_lot import ParkingTariff, PublicLot

ROOT = Path(__file__).resolve().parents[1]
GIS_SNAPSHOT = ROOT / "reports/audits/public_parking_pricing_final_fix_2026-12-10.csv"
OUTPUT_COVERAGE = ROOT / "reports/audits/entry_time_fallback_coverage_2026-12-10.csv"
OUTPUT_INVENTORY = ROOT / "reports/audits/entry_time_fallback_inventory_2026-12-10.csv"
TZ = ZoneInfo("Asia/Jerusalem")
DURATIONS = (30, 60, 120, 180)
PERIODS = {
    "daytime": (2026, 12, 10, 12, 0),
    "evening": (2026, 12, 10, 19, 0),
    "nighttime": (2026, 12, 11, 1, 0),
    "cross_day_to_night": (2026, 12, 10, 18, 45),
    "cross_night_to_day": (2026, 12, 11, 6, 45),
    "overnight": (2026, 12, 10, 23, 0),
    "friday": (2026, 12, 11, 12, 0),
    "saturday": (2026, 12, 12, 12, 0),
}
CATEGORIES = ("verified", "estimated", "explicit_free", "unknown")
FALLBACK_LIMITATION = "Assumed the tariff applicable at entry remains in effect through exit; the source does not define this day/night billing transition."


def _active_gis_ids() -> set[str]:
    with GIS_SNAPSHOT.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {row["lot_id"] for row in rows if row["present_in_latest_gis_cycle"].lower() == "true"}


def _before_fallback(tariff: Tariff) -> Tariff:
    """Reapply v1 window-end behavior while leaving explicit continuation intact."""
    windows = tuple(
        replace(
            window,
            stay_valid_until_window_end=(
                window.stay_valid_until_window_end
                or window.fixed_entry_agorot is not None
                or not window.continues_after_end
            ),
        )
        for window in tariff.pricing_windows
    )
    return replace(tariff, pricing_windows=windows)


def _category(calculation: PriceCalculation, tariff: Tariff, record: ParkingTariff | None) -> str:
    if record is None or calculation.total_agorot is None:
        return "unknown"
    if calculation.status == "exact" and record.verification_status == "verified":
        return "verified"
    if calculation.status == "estimated":
        if tariff.published_free and calculation.total_agorot == 0:
            return "explicit_free"
        return "estimated"
    return "unknown"


def _source_hash(lot_ids: list[str], tariff_rows: list[ParkingTariff], gis_ids: set[str]) -> str:
    evidence = {
        "lot_ids": lot_ids,
        "active_gis_ids": sorted(gis_ids),
        "proposed_aliases_excluded_for_127_cohort": sorted(APPROVED_CANONICAL_LOT_ALIASES),
        "tariffs": [
            [
                row.lot_id,
                row.version,
                row.source_fingerprint,
                row.verification_status,
                row.effective_from.isoformat() if row.effective_from else None,
                row.effective_until.isoformat() if row.effective_until else None,
            ]
            for row in sorted(tariff_rows, key=lambda item: (item.lot_id, item.version))
        ],
    }
    encoded = json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


async def measure() -> None:
    gis_ids = _active_gis_ids()
    engine = create_async_engine(settings.DATABASE_URL, pool_size=1, max_overflow=0)
    try:
        async with AsyncSession(engine) as session:
            await session.execute(text("SET TRANSACTION READ ONLY"))
            identity = (
                await session.execute(
                    text(
                        "SELECT current_database(), current_user, "
                        "current_setting('transaction_read_only')"
                    )
                )
            ).one()
            if identity[2] != "on":
                raise RuntimeError("database transaction is not read-only")

            lots = list((await session.scalars(select(PublicLot).order_by(PublicLot.id))).all())
            lot_ids = [lot.id for lot in lots]
            if len(lot_ids) != 145:
                raise RuntimeError(f"frozen inventory expected 145 lots, found {len(lot_ids)}")
            if not gis_ids.issubset(set(lot_ids)) or len(gis_ids) != 94:
                raise RuntimeError(
                    f"GIS snapshot expected 94 inventory members, found {len(gis_ids)}"
                )
            canonical_ids = set(lot_ids) - set(APPROVED_CANONICAL_LOT_ALIASES)
            if len(canonical_ids) != 127:
                raise RuntimeError(
                    f"proposed canonical cohort expected 127 lots, found {len(canonical_ids)}"
                )
            tariff_rows = list(
                (
                    await session.scalars(
                        select(ParkingTariff).order_by(ParkingTariff.lot_id, ParkingTariff.version)
                    )
                ).all()
            )
            snapshot_sha = _source_hash(lot_ids, tariff_rows, gis_ids)
            rows_by_lot = {lot.id: lot for lot in lots}
            fingerprints: dict[str, list[str]] = {lot_id: [] for lot_id in lot_ids}
            statuses: dict[str, list[str]] = {lot_id: [] for lot_id in lot_ids}
            for tariff in tariff_rows:
                fingerprints[tariff.lot_id].append(tariff.source_fingerprint)
                statuses[tariff.lot_id].append(tariff.verification_status)

            cohorts = {
                "all_source_records_145": set(lot_ids),
                "proposed_canonical_identities_127": canonical_ids,
                "active_gis_lots_94": gis_ids,
            }
            inventory_fields = (
                "lot_id",
                "name",
                "source_id",
                "in_active_gis_snapshot",
                "in_proposed_canonical_cohort",
                "tariff_observation_count",
                "tariff_fingerprints",
                "verification_statuses",
                "snapshot_sha256",
            )
            OUTPUT_INVENTORY.parent.mkdir(parents=True, exist_ok=True)
            with OUTPUT_INVENTORY.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=inventory_fields, lineterminator="\n")
                writer.writeheader()
                for lot_id in lot_ids:
                    lot = rows_by_lot[lot_id]
                    writer.writerow(
                        {
                            "lot_id": lot_id,
                            "name": lot.name,
                            "source_id": lot.source_id,
                            "in_active_gis_snapshot": lot_id in gis_ids,
                            "in_proposed_canonical_cohort": lot_id in canonical_ids,
                            "tariff_observation_count": len(fingerprints[lot_id]),
                            "tariff_fingerprints": ";".join(fingerprints[lot_id]),
                            "verification_statuses": ";".join(statuses[lot_id]),
                            "snapshot_sha256": snapshot_sha,
                        }
                    )

            aggregations: dict[tuple[str, str, int, str], int] = {}
            fallbacks: dict[tuple[str, str, int], int] = {}
            any_priceable_before = {name: set() for name in cohorts}
            any_priceable_after = {name: set() for name in cohorts}
            quote_cases_before = {name: 0 for name in cohorts}
            quote_cases_after = {name: 0 for name in cohorts}

            for period, components in PERIODS.items():
                arrival = datetime(*components, tzinfo=TZ)
                for duration in DURATIONS:
                    exit_at = arrival + timedelta(minutes=duration)
                    stays = {lot_id: (arrival, exit_at) for lot_id in lot_ids}
                    resolved = await resolve_tariffs_for_stays(session, stays)
                    scenario_counts = {
                        name: {status: 0 for status in CATEGORIES} for name in cohorts
                    }
                    scenario_fallbacks = {name: 0 for name in cohorts}
                    for lot_id, (tariff, record) in resolved.items():
                        before_tariff = _before_fallback(tariff)
                        before = calculate_price(
                            duration_minutes=duration,
                            tariff=before_tariff,
                            arrival_at=arrival,
                        )
                        after = calculate_price(
                            duration_minutes=duration,
                            tariff=tariff,
                            arrival_at=arrival,
                        )
                        before_class = _category(before, before_tariff, record)
                        after_class = _category(after, tariff, record)
                        for cohort_name, ids in cohorts.items():
                            if lot_id not in ids:
                                continue
                            scenario_counts[cohort_name][f"before_{before_class}"] = (
                                scenario_counts[cohort_name].get(f"before_{before_class}", 0) + 1
                            )
                            scenario_counts[cohort_name][f"after_{after_class}"] = (
                                scenario_counts[cohort_name].get(f"after_{after_class}", 0) + 1
                            )
                            if before_class != "unknown":
                                any_priceable_before[cohort_name].add(lot_id)
                                quote_cases_before[cohort_name] += 1
                            if after_class != "unknown":
                                any_priceable_after[cohort_name].add(lot_id)
                                quote_cases_after[cohort_name] += 1
                            if FALLBACK_LIMITATION in after.limitations:
                                scenario_fallbacks[cohort_name] += 1

                    for cohort_name, ids in cohorts.items():
                        denominator = len(ids)
                        for status in CATEGORIES:
                            for phase in ("before", "after"):
                                value = scenario_counts[cohort_name].get(f"{phase}_{status}", 0)
                                aggregations[
                                    (
                                        cohort_name,
                                        f"{period}:{duration}",
                                        denominator,
                                        f"{phase}_{status}",
                                    )
                                ] = value
                        fallbacks[(cohort_name, period, duration)] = scenario_fallbacks[cohort_name]

            coverage_fields = (
                "cohort",
                "cohort_size",
                "inventory_snapshot_sha256",
                "period",
                "duration_minutes",
                "before_verified",
                "before_estimated",
                "before_explicit_free",
                "before_unknown",
                "after_verified",
                "after_estimated",
                "after_explicit_free",
                "after_unknown",
                "new_fallback_quotes",
            )
            with OUTPUT_COVERAGE.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=coverage_fields, lineterminator="\n")
                writer.writeheader()
                for cohort_name, ids in cohorts.items():
                    for period in PERIODS:
                        for duration in DURATIONS:
                            prefix = f"{period}:{duration}"
                            result = {
                                "cohort": cohort_name,
                                "cohort_size": len(ids),
                                "inventory_snapshot_sha256": snapshot_sha,
                                "period": period,
                                "duration_minutes": duration,
                                "new_fallback_quotes": fallbacks[(cohort_name, period, duration)],
                            }
                            for phase in ("before", "after"):
                                for status in CATEGORIES:
                                    result[f"{phase}_{status}"] = aggregations[
                                        (cohort_name, prefix, len(ids), f"{phase}_{status}")
                                    ]
                            writer.writerow(result)

            print(
                {
                    "database": identity[0],
                    "role": identity[1],
                    "read_only": identity[2],
                    "lots": len(lot_ids),
                    "tariff_observations": len(tariff_rows),
                    "active_gis_lots": len(gis_ids),
                    "proposed_canonical_identities": len(canonical_ids),
                    "inventory_snapshot_sha256": snapshot_sha,
                    "cohorts": {
                        name: {
                            "priceable_quote_cases_before": quote_cases_before[name],
                            "priceable_quote_cases_after": quote_cases_after[name],
                            "priceable_case_delta": quote_cases_after[name]
                            - quote_cases_before[name],
                            "unique_lots_before": len(any_priceable_before[name]),
                            "unique_lots_after": len(any_priceable_after[name]),
                            "unique_lot_delta": len(
                                any_priceable_after[name] - any_priceable_before[name]
                            ),
                        }
                        for name in cohorts
                    },
                    "coverage_csv": str(OUTPUT_COVERAGE.relative_to(ROOT)),
                    "inventory_csv": str(OUTPUT_INVENTORY.relative_to(ROOT)),
                }
            )
            await session.rollback()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(measure())
