from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.forecast_training import refresh_real_stats
from services.public_lots_service.services.gate_counter import cv_enabled_ids
from services.public_lots_service.services.gis_client import GISLotRaw
from services.shared.models import LotStatus, OccupancySnapshot, PublicLot
from services.shared.models.user import DEFAULT_CITY

LOT_ID_PREFIX = "tlv_"
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
PROVIDER_TZ = ZoneInfo("Asia/Jerusalem")
COLLECTION_WINDOW_SECONDS = 600


def lot_id_for(source_id: str) -> str:
    return f"{LOT_ID_PREFIX}{source_id}"


def _gis_observed_at(epoch_ms: int | None, fetched_at: datetime) -> datetime | None:
    if not isinstance(epoch_ms, int) or isinstance(epoch_ms, bool) or epoch_ms <= 0:
        return None
    try:
        encoded = EPOCH + timedelta(milliseconds=epoch_ms)
        # Layer 970 encodes the local wall clock as an epoch value. Interpret those clock
        # fields in the provider timezone before converting them to a real UTC instant.
        observed_at = encoded.replace(tzinfo=None).replace(tzinfo=PROVIDER_TZ).astimezone(UTC)
    except OverflowError:
        return None
    return observed_at if observed_at <= fetched_at else None


def _collection_window_start(fetched_at: datetime) -> datetime:
    """Keep fetched_at exact while grouping collections by UTC transport time."""
    epoch_seconds = int(fetched_at.astimezone(UTC).timestamp())
    return datetime.fromtimestamp(epoch_seconds - epoch_seconds % COLLECTION_WINDOW_SECONDS, tz=UTC)


async def ingest_lots(
    session: AsyncSession,
    raws: list[GISLotRaw],
    now: datetime | None = None,
    source: str = "live",
) -> dict[str, int]:
    """Upsert lots and record one snapshot per lot (``source``: live | sample). Commits.

    Lots counted by a gate camera keep their camera status: the GIS poll still refreshes their
    name, position and tariffs, but writes no status and no snapshot for them.
    """
    now = now or datetime.now(UTC)
    counted = await cv_enabled_ids(session, [lot_id_for(r.lot_id) for r in raws])
    snapshots = 0
    changed_lot_ids: list[str] = []
    for raw in raws:
        lot_id = lot_id_for(raw.lot_id)
        values = {
            "id": lot_id,
            "source_id": raw.lot_id,
            "name": raw.name,
            "lat": raw.lat,
            "lon": raw.lon,
            "status": raw.status,
            "city": DEFAULT_CITY,
            "tariff_day": raw.tariff_day,
            "tariff_night": raw.tariff_night,
            "address": raw.address,
            "capacity": raw.capacity,
            "tariff_daily": raw.tariff_daily,
            "tariff_notes": raw.tariff_notes,
            "opening_hours": raw.opening_hours,
            "tariff_day_text": raw.tariff_day_text,
            "tariff_night_text": raw.tariff_night_text,
            "tariff_daily_text": raw.tariff_daily_text,
        }
        stmt = insert(PublicLot).values(**values)
        camera = values["id"] in counted
        skip = ("id", "city", "status", "capacity") if camera else ("id", "city")
        lot_update = {k: v for k, v in values.items() if k not in skip}
        await session.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=lot_update))
        if camera:
            continue
        observed_at = now if source == "sample" else _gis_observed_at(raw.observed_at, now)
        status = raw.status if observed_at is not None else LotStatus.UNKNOWN
        snapshot_values = {
            "lot_id": values["id"],
            # An UNKNOWN marker records when the poll found no usable observation.
            "observed_at": observed_at or now,
            "fetched_at": now,
            "status": status,
            "confidence": 0.0 if status == LotStatus.UNKNOWN else 1.0,
            "source": source,
            "collection_window_start": _collection_window_start(now) if source == "live" else None,
        }
        if source != "live":
            session.add(OccupancySnapshot(**snapshot_values))
            snapshots += 1
            continue

        inserted_id = (
            await session.execute(
                insert(OccupancySnapshot)
                .values(**snapshot_values)
                .on_conflict_do_nothing()
                .returning(OccupancySnapshot.id)
            )
        ).scalar_one_or_none()
        if inserted_id is not None:
            snapshots += 1
            changed_lot_ids.append(lot_id)
            continue

        # Later evidence in the same window replaces the selected reading. A retry
        # at the same fetched_at is idempotent; no timestamp is rounded or fabricated.
        updated_id = (
            await session.execute(
                update(OccupancySnapshot)
                .where(
                    OccupancySnapshot.lot_id == values["id"],
                    OccupancySnapshot.source == "live",
                    OccupancySnapshot.collection_window_start
                    == snapshot_values["collection_window_start"],
                    OccupancySnapshot.fetched_at < now,
                )
                .values(
                    observed_at=snapshot_values["observed_at"],
                    fetched_at=now,
                    status=status,
                    confidence=snapshot_values["confidence"],
                )
                .returning(OccupancySnapshot.id)
            )
        ).scalar_one_or_none()
        if updated_id is not None:
            changed_lot_ids.append(lot_id)
    await session.flush()
    stats = await refresh_real_stats(session, changed_lot_ids, now) if changed_lot_ids else 0
    await session.commit()
    return {
        "lots_upserted": len(raws),
        "snapshots_created": snapshots,
        "forecast_bins": stats,
    }
