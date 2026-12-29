"""Persistent, versioned storage for source-backed parking tariff evidence."""

from __future__ import annotations

import hashlib
import json
import re
from collections import OrderedDict
from datetime import UTC, date, datetime
from typing import cast
from urllib.parse import urlsplit

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.pricing import CapPolicy, PricingWindow, Tariff
from services.public_lots_service.services.tariff_registry import stay_dates
from services.shared.models import ParkingOperator, ParkingTariff, PublicLot

DEMO_TARIFF_RULE = "demo_hourly"  # the only rule type of the demo lot's invented tariff


def _fingerprint(
    *,
    lot_id: str,
    operator_id: str | None,
    source_name: str,
    source_url: str,
    raw_source_text: str,
    effective_from: date | None,
    effective_until: date | None,
    verification_status: str,
    rules: list[dict[str, object]],
    discount_conditions: list[dict[str, object]],
) -> str:
    """Checksum (SHA-256) of a tariff's content: lot, operator, source, effective dates, status,
    rules and discount conditions. The same content always gives the same checksum, so an
    identical tariff is recognized and not stored twice.
    """
    payload = {
        "lot_id": lot_id,
        "operator_id": operator_id,
        "source_name": source_name,
        "source_url": source_url,
        "raw_source_text": raw_source_text,
        "effective_from": effective_from.isoformat() if effective_from else None,
        "effective_until": effective_until.isoformat() if effective_until else None,
        "verification_status": verification_status,
        "rules": rules,
        "discount_conditions": discount_conditions,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


async def upsert_operator(
    session: AsyncSession,
    *,
    operator_id: str,
    name: str,
    website_url: str | None = None,
) -> ParkingOperator:
    """Save a parking operator (the company that runs lots), or return the one that already exists.

    The id and name are required, and the website must be an https link. If an operator with this id
    already exists with different details, it raises ValueError instead of quietly changing it.
    """
    if not operator_id.strip() or not name.strip():
        raise ValueError("operator ID and name are required")
    if website_url is not None:
        parsed_url = urlsplit(website_url)
        if parsed_url.scheme != "https" or not parsed_url.hostname:
            raise ValueError("operator website URL must use HTTPS")
    existing = await session.get(ParkingOperator, operator_id)
    if existing is not None:
        if existing.name != name or existing.website_url != website_url:
            raise ValueError("operator identity is already registered with different metadata")
        return existing
    operator = ParkingOperator(id=operator_id, name=name, website_url=website_url)
    session.add(operator)
    await session.flush()
    return operator


async def upsert_tariff(
    session: AsyncSession,
    *,
    lot_id: str,
    operator_id: str | None = None,
    source_name: str,
    source_url: str,
    effective_from: date | None,
    effective_until: date | None,
    verification_status: str,
    raw_source_text: str,
    rules: list[dict[str, object]],
    discount_conditions: list[dict[str, object]] | None = None,
    collected_at: datetime | None = None,
    verified_at: datetime | None = None,
) -> ParkingTariff:
    """Save one new version of a lot's tariff (price rules), with the evidence it came from.

    It checks the input first: the source link must be https, the status must be unverified,
    verified or retired, a verified tariff needs a verification time and a start date, and the end
    date cannot be before the start. The lot (and the operator, if given) must exist. The tariff
    content gets a checksum. If the same content was already saved for this lot, the old row is
    returned and nothing new is added. Otherwise a new row is added with the next version number.
    """
    if not lot_id.strip() or not source_name.strip() or not raw_source_text.strip():
        raise ValueError("lot, source name, and raw source text are required")
    parsed_url = urlsplit(source_url)
    if parsed_url.scheme != "https" or not parsed_url.hostname:
        raise ValueError("tariff source URL must use HTTPS")
    if verification_status not in {"unverified", "verified", "retired"}:
        raise ValueError("unsupported tariff verification status")
    if verification_status == "verified" and verified_at is None:
        raise ValueError("verified tariff requires a verification timestamp")
    if verification_status == "verified" and effective_from is None:
        raise ValueError("verified tariff requires an effective-from date")
    if (
        effective_until is not None
        and effective_from is not None
        and effective_until < effective_from
    ):
        raise ValueError("tariff effective_until precedes effective_from")
    collected = collected_at or datetime.now(UTC)
    if collected.tzinfo is None or collected.utcoffset() is None:
        raise ValueError("collected_at must be timezone-aware")
    if verified_at is not None and (verified_at.tzinfo is None or verified_at.utcoffset() is None):
        raise ValueError("verified_at must be timezone-aware")
    discounts = discount_conditions or []
    lot_row = await session.scalar(
        select(PublicLot.id).where(PublicLot.id == lot_id).with_for_update()
    )
    if lot_row is None:
        raise ValueError("tariff lot_id does not exist")
    if operator_id is not None and await session.get(ParkingOperator, operator_id) is None:
        raise ValueError("tariff operator_id does not exist")
    fingerprint = _fingerprint(
        lot_id=lot_id,
        operator_id=operator_id,
        source_name=source_name,
        source_url=source_url,
        raw_source_text=raw_source_text,
        effective_from=effective_from,
        effective_until=effective_until,
        verification_status=verification_status,
        rules=rules,
        discount_conditions=discounts,
    )
    existing = await session.scalar(
        select(ParkingTariff).where(
            ParkingTariff.lot_id == lot_id,
            ParkingTariff.source_fingerprint == fingerprint,
        )
    )
    if existing is not None:
        return existing
    version = (
        await session.scalar(
            select(func.max(ParkingTariff.version)).where(ParkingTariff.lot_id == lot_id)
        )
        or 0
    ) + 1
    record = ParkingTariff(
        lot_id=lot_id,
        operator_id=operator_id,
        version=version,
        source_fingerprint=fingerprint,
        source_name=source_name,
        source_url=source_url,
        raw_source_text=raw_source_text,
        collected_at=collected,
        verified_at=verified_at,
        effective_from=effective_from,
        effective_until=effective_until,
        verification_status=verification_status,
        rules=rules,
        discount_conditions=discounts,
    )
    session.add(record)
    await session.flush()
    return record


async def find_current_tariff(
    session: AsyncSession, lot_id: str, on_date: date
) -> ParkingTariff | None:
    """Find the verified tariff that is in force for a lot on a date, or None.

    It loads the verified tariffs whose dates include the day, newest version first, and
    `_select_current_tariff` chooses one.
    """
    records = list(
        (
            await session.scalars(
                select(ParkingTariff)
                .where(
                    ParkingTariff.lot_id == lot_id,
                    ParkingTariff.verification_status == "verified",
                    ParkingTariff.effective_from <= on_date,
                    (
                        ParkingTariff.effective_until.is_(None)
                        | (ParkingTariff.effective_until >= on_date)
                    ),
                )
                .order_by(ParkingTariff.version.desc(), ParkingTariff.effective_from.desc())
            )
        ).all()
    )
    return _select_current_tariff(records, on_date)


def _select_current_tariff(records: list[ParkingTariff], on_date: date) -> ParkingTariff | None:
    """The tariff in force on the date: verified, started on or before the date, not yet ended, and
    the one with the highest version (then latest start). None when there is none.
    """
    records = sorted(
        (
            record
            for record in records
            if record.verification_status == "verified"
            and record.effective_from is not None
            and record.effective_from <= on_date
            and (record.effective_until is None or record.effective_until >= on_date)
        ),
        key=lambda record: (record.version, record.effective_from or date.min),
        reverse=True,
    )
    if not records:
        return None

    # A newer version from the same source replaces its earlier observation.
    # Independent sources remain eligible evidence and must agree before a quote.
    newest_by_source: OrderedDict[tuple[str, str], ParkingTariff] = OrderedDict()
    for record in records:
        newest_by_source.setdefault((record.source_name, record.source_url), record)
    # Municipal GIS is the primary public-tariff source. Keep operator observations
    # in history, but use them only when no applicable verified GIS source exists.
    gis_sources = [record for record in newest_by_source.values() if _is_gis_source(record)]
    selected_sources = gis_sources or list(newest_by_source.values())
    signatures = {
        (
            json.dumps(record.rules, sort_keys=True, separators=(",", ":")),
            json.dumps(record.discount_conditions, sort_keys=True, separators=(",", ":")),
        )
        for record in selected_sources
    }
    if len(signatures) != 1:
        return None

    return max(
        selected_sources,
        key=lambda record: (record.effective_from or date.min, record.version),
    )


def _is_gis_source(record: ParkingTariff) -> bool:
    """True when the tariff's source is a Tel Aviv municipal GIS map or feature service (https,
    host gisn.tel-aviv.gov.il).
    """
    parsed = urlsplit(record.source_url)
    return (
        parsed.scheme == "https"
        and parsed.hostname == "gisn.tel-aviv.gov.il"
        and ("/MapServer/" in parsed.path or "/FeatureServer/" in parsed.path)
    )


async def resolve_tariff_for_stay(
    session: AsyncSession,
    lot_id: str,
    arrival_at: datetime,
    exit_at: datetime,
    tariff_version: int | None = None,
    *,
    _records: list[ParkingTariff] | None = None,
) -> tuple[Tariff, ParkingTariff | None]:
    """Find the tariff to use for a stay and turn it into a Tariff object that the price calculator
    understands.

    It returns (tariff, database record). The tariff is "empty" (unknown price) when: there is no
    matching record, the requested version does not exist or is retired, the stay goes past the end
    date of the tariff, a newer version starts during the stay, or the rules are not a simple shape
    the calculator can price exactly. The shapes that work are: one hourly rule (optionally a daily
    maximum and a free-minutes rule), or one fixed entry fee (optionally a free-minutes rule). If
    there is no verified tariff, it tries a published estimate (see `_select_published_estimate`).
    Only verified rules can give an exact price.
    """
    first_day, last_day = stay_dates(arrival_at, exit_at)
    if _records is None:
        _records = list(
            (
                await session.scalars(
                    select(ParkingTariff).where(
                        ParkingTariff.lot_id == lot_id,
                        or_(
                            ParkingTariff.verification_status == "unverified",
                            and_(
                                ParkingTariff.verification_status == "verified",
                                ParkingTariff.effective_from <= last_day,
                                (
                                    ParkingTariff.effective_until.is_(None)
                                    | (ParkingTariff.effective_until >= first_day)
                                ),
                            ),
                        ),
                    )
                )
            ).all()
        )
    record = _select_current_tariff(_records, first_day)
    requested_record: ParkingTariff | None = None
    if tariff_version is not None:
        matches = [item for item in _records if item.version == tariff_version]
        if len(matches) != 1 or matches[0].verification_status == "retired":
            return Tariff(hourly_agorot=None), None
        requested_record = matches[0]
        if (
            requested_record.effective_from is not None
            and requested_record.effective_from > first_day
        ) or (
            requested_record.effective_until is not None
            and requested_record.effective_until < last_day
        ):
            return Tariff(hourly_agorot=None), requested_record
        if requested_record.verification_status == "unverified":
            superseded = requested_record.effective_from is None and any(
                item.lot_id == lot_id
                and item.source_name == requested_record.source_name
                and item.source_url == requested_record.source_url
                and item.version > requested_record.version
                and item.verification_status != "retired"
                for item in _records
            )
            if superseded:
                return Tariff(hourly_agorot=None), None
            estimate_record, estimate_tariff = _select_published_estimate(
                _records, lot_id, requested_record=requested_record
            )
            if estimate_record is not None and estimate_tariff is not None:
                return estimate_tariff, estimate_record
            return Tariff(hourly_agorot=None), requested_record
        if record is None or record.version != tariff_version:
            return Tariff(hourly_agorot=None), None
    if record is None:
        estimate_record, estimate_tariff = _select_published_estimate(_records, lot_id)
        if estimate_record is not None and estimate_tariff is not None:
            return estimate_tariff, estimate_record
        return Tariff(hourly_agorot=None), None
    if tariff_version is not None and record.version != tariff_version:
        return Tariff(hourly_agorot=None), None
    if record.effective_until is not None and last_day > record.effective_until:
        return Tariff(hourly_agorot=None), None
    next_version = any(
        tariff.lot_id == lot_id
        and tariff.verification_status == "verified"
        and tariff.effective_from is not None
        and first_day < tariff.effective_from <= last_day
        for tariff in _records
    )
    if next_version:
        return Tariff(hourly_agorot=None), record

    hourly = [rule for rule in record.rules if rule.get("type") == "hourly"]
    caps = [rule for rule in record.rules if rule.get("type") == "daily_max"]
    entries = [rule for rule in record.rules if rule.get("type") == "fixed_entry"]
    free_stays = [rule for rule in record.rules if rule.get("type") == "free_stay"]
    if entries:
        if (
            len(entries) != 1
            or hourly
            or caps
            or len(free_stays) > 1
            or len(entries) + len(free_stays) != len(record.rules)
        ):
            return Tariff(hourly_agorot=None), record
        entry = entries[0]
        amount = entry.get("amount_agorot")
        valid_minutes = entry.get("valid_minutes")
        if (
            set(entry) != {"type", "amount_agorot", "valid_minutes"}
            or not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount < 0
            or not isinstance(valid_minutes, int)
            or isinstance(valid_minutes, bool)
            or valid_minutes <= 0
        ):
            return Tariff(hourly_agorot=None), record
        free_minutes = 0
        if free_stays:
            free_rule = free_stays[0]
            candidate_free_minutes = free_rule.get("minutes")
            if (
                set(free_rule) != {"type", "minutes"}
                or not isinstance(candidate_free_minutes, int)
                or isinstance(candidate_free_minutes, bool)
                or not 0 <= candidate_free_minutes <= valid_minutes
            ):
                return Tariff(hourly_agorot=None), record
            free_minutes = candidate_free_minutes
        return (
            Tariff(
                hourly_agorot=None,
                verified=True,
                source=record.source_url,
                currency="ILS",
                billing_unit="entry",
                entry_fee_agorot=amount,
                entry_valid_minutes=valid_minutes,
                free_stay_minutes=free_minutes,
            ),
            record,
        )
    if (
        len(hourly) != 1
        or len(caps) > 1
        or len(free_stays) > 1
        or len(hourly) + len(caps) + len(free_stays) != len(record.rules)
    ):
        return Tariff(hourly_agorot=None), record
    hourly_rule = hourly[0]
    rate = hourly_rule.get("amount_agorot")
    increment = hourly_rule.get("increment_minutes")
    if (
        set(hourly_rule) != {"type", "amount_agorot", "increment_minutes"}
        or not isinstance(rate, int)
        or isinstance(rate, bool)
        or rate < 0
        or not isinstance(increment, int)
        or isinstance(increment, bool)
        or increment <= 0
    ):
        return Tariff(hourly_agorot=None), record
    cap_amount: int | None = None
    cap_policy: CapPolicy | None = None
    if caps:
        amount = caps[0].get("amount_agorot")
        policy = caps[0].get("cap_policy")
        if (
            set(caps[0]) != {"type", "amount_agorot", "cap_policy"}
            or not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount < 0
            or policy not in {"entry", "rolling_24_hours"}
        ):
            return Tariff(hourly_agorot=None), record
        cap_amount = amount
        cap_policy = cast(CapPolicy, policy)
    free_minutes = 0
    if free_stays:
        free_rule = free_stays[0]
        candidate_free_minutes = free_rule.get("minutes")
        if (
            set(free_rule) != {"type", "minutes"}
            or not isinstance(candidate_free_minutes, int)
            or isinstance(candidate_free_minutes, bool)
            or candidate_free_minutes < 0
        ):
            return Tariff(hourly_agorot=None), record
        free_minutes = candidate_free_minutes
    return (
        Tariff(
            hourly_agorot=rate,
            daily_max_agorot=cap_amount,
            verified=True,
            source=record.source_url,
            currency="ILS",
            billing_unit="hour",
            billing_increment_minutes=increment,
            cap_policy=cap_policy,
            free_stay_minutes=free_minutes,
        ),
        record,
    )


def _select_published_estimate(
    records: list[ParkingTariff],
    lot_id: str,
    *,
    requested_record: ParkingTariff | None = None,
) -> tuple[ParkingTariff | None, Tariff | None]:
    """Look for an unverified tariff that can still give a price estimate from its published source.

    It can use a demo tariff, a policy schedule, a derived hourly price grid, or simple GIS rules.
    The result is always an estimate, never an exact price. Returns (record, tariff), or (None,
    None) if nothing fits.
    """
    demo_candidates = [
        record
        for record in ([requested_record] if requested_record is not None else records)
        if record.lot_id == lot_id and _demo_tariff(record) is not None
    ]
    if demo_candidates:
        record = max(demo_candidates, key=lambda item: item.version)
        return record, _demo_tariff(record)
    policy_candidates = [
        record
        for record in records
        if record.lot_id == lot_id
        and record.verification_status == "unverified"
        and record.source_name.startswith("Pricing policy v2")
    ]
    if requested_record is not None and requested_record.source_name.startswith(
        "Pricing policy v2"
    ):
        policy_candidates = [requested_record]
    if policy_candidates:
        record = max(policy_candidates, key=lambda item: (item.collected_at, item.version))
        estimate = _build_policy_estimate(record)
        if estimate is not None:
            return record, estimate
    gis_candidates = [
        record
        for record in records
        if record.lot_id == lot_id
        and record.verification_status == "unverified"
        and _is_gis_source(record)
        and record.raw_source_text.strip()
    ]
    if requested_record is not None:
        if requested_record not in gis_candidates:
            return None, None
        requested_source = (requested_record.source_name, requested_record.source_url)
        requested_by_source: dict[tuple[str, str], ParkingTariff] = {}
        for candidate in gis_candidates:
            key = (candidate.source_name, candidate.source_url)
            old = requested_by_source.get(key)
            if key == requested_source:
                requested_by_source[key] = requested_record
            elif old is None or (candidate.collected_at, candidate.version) > (
                old.collected_at,
                old.version,
            ):
                requested_by_source[key] = candidate
        gis_candidates = list(requested_by_source.values())
    if gis_candidates:
        candidate_by_source: dict[tuple[str, str], ParkingTariff] = {}
        for candidate in gis_candidates:
            key = (candidate.source_name, candidate.source_url)
            old = candidate_by_source.get(key)
            if old is None or (candidate.collected_at, candidate.version) > (
                old.collected_at,
                old.version,
            ):
                candidate_by_source[key] = candidate
        signatures = {
            json.dumps((candidate.rules, candidate.discount_conditions), sort_keys=True)
            for candidate in candidate_by_source.values()
        }
        # Unsupported GIS observations remain in history; an independently
        # published official operator estimate may serve as the documented fallback.
        newest = max(
            candidate_by_source.values(), key=lambda item: (item.collected_at, item.version)
        )
        if len(signatures) != 1 or not (
            _gis_estimate_supported(newest) or _build_gis_day_night_estimate(newest) is not None
        ):
            gis_candidates = []
    if gis_candidates:
        # Keep the latest observation from each GIS endpoint. If independent GIS
        # sources disagree, fail closed rather than choosing whichever is newer.
        source_latest: dict[tuple[str, str], ParkingTariff] = {}
        for record in gis_candidates:
            key = (record.source_name, record.source_url)
            current = source_latest.get(key)
            if requested_record is not None and key == (
                requested_record.source_name,
                requested_record.source_url,
            ):
                source_latest[key] = requested_record
            elif current is None or (record.collected_at, record.version) > (
                current.collected_at,
                current.version,
            ):
                source_latest[key] = record
        latest_gis = list(source_latest.values())
        signatures = {
            json.dumps((record.rules, record.discount_conditions), sort_keys=True)
            for record in latest_gis
        }
        if len(signatures) != 1:
            return None, None
        record = requested_record or max(
            latest_gis, key=lambda item: (item.collected_at, item.version)
        )
        windowed_estimate = _build_gis_day_night_estimate(record, records)
        if windowed_estimate is not None:
            return record, windowed_estimate
        rules = record.rules
        free_parking = [rule for rule in rules if rule.get("type") == "free_parking"]
        if free_parking:
            if (
                len(free_parking) != 1
                or len(rules) != 1
                or set(free_parking[0]) - {"type", "source_components"}
                or not _explicit_free_source(record, free_parking[0])
            ):
                return None, None
            return record, Tariff(
                hourly_agorot=None,
                verified=False,
                source=record.source_url,
                currency="ILS",
                estimate_only=True,
                published_free=True,
                estimate_limitations=(
                    "Published source states parking is free; entrance signage may differ.",
                    "The GIS layer does not publish a tariff effective date.",
                ),
            )
        free = [rule for rule in rules if rule.get("type") == "free_stay"]
        hourly = [rule for rule in rules if rule.get("type") == "first_hour_increment"]
        fixed = [rule for rule in rules if rule.get("type") == "fixed_entry"]
        if len(free) > 1 or len(hourly) + len(fixed) != 1 or len(rules) != len(free) + 1:
            return None, None
        free_minutes = free[0].get("minutes", 0) if free else 0
        if not isinstance(free_minutes, int) or isinstance(free_minutes, bool) or free_minutes < 0:
            return None, None
        # A GIS time-window field means the pattern is conditional. Until its
        # calendar semantics are parsed, do not apply it to an arbitrary arrival.
        selected = (hourly or fixed)[0]
        if _has_calendar_window(selected):
            return None, None
        metadata = {"source_component", "source_components", "window_texts", "window_text"}
        if hourly:
            rule = hourly[0]
            allowed = {
                "type",
                "first_hour_agorot",
                "increment_minutes",
                "increment_agorot",
            } | metadata
            first = rule.get("first_hour_agorot")
            increment = rule.get("increment_minutes")
            amount = rule.get("increment_agorot")
            if (
                set(rule) - metadata
                != {"type", "first_hour_agorot", "increment_minutes", "increment_agorot"}
                or set(rule) - allowed
                or any(
                    not isinstance(value, int) or isinstance(value, bool) or value < 0
                    for value in (first, amount)
                )
                or not isinstance(increment, int)
                or isinstance(increment, bool)
                or increment <= 0
                or increment > 60
            ):
                return None, None
            limitations = [
                "Published municipal GIS tariff is an estimate; no effective date is published.",
                "Resident discounts are excluded unless profile eligibility is verified.",
                "Entrance signage controls if it differs from the published source.",
            ]
            if any(
                other.lot_id == lot_id
                and other.verification_status == "unverified"
                and not _is_gis_source(other)
                and other.rules != record.rules
                for other in records
            ):
                limitations.append(
                    "A conflicting secondary operator observation is retained; GIS is the primary source."
                )
            estimate = Tariff(
                hourly_agorot=None,
                verified=False,
                source=record.source_url,
                currency="ILS",
                billing_unit="first_hour_increment",
                billing_increment_minutes=increment,
                first_hour_agorot=cast(int | None, first),
                incremental_agorot=cast(int | None, amount),
                free_stay_minutes=cast(int, free_minutes),
                estimate_only=True,
                estimate_limitations=tuple(limitations),
            )
            return record, estimate
        rule = fixed[0]
        amount = rule.get("amount_agorot")
        valid = rule.get("valid_minutes")
        if (
            set(rule) - metadata != {"type", "amount_agorot", "valid_minutes"}
            or not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount < 0
            or not isinstance(valid, int)
            or isinstance(valid, bool)
            or valid <= 0
        ):
            return None, None
        limitations = [
            "Published municipal GIS tariff is an estimate; no effective date is published.",
            "Resident discounts are excluded unless profile eligibility is verified.",
            "Entrance signage controls if it differs from the published source.",
        ]
        if any(
            other.lot_id == lot_id
            and other.verification_status == "unverified"
            and not _is_gis_source(other)
            and other.rules != record.rules
            for other in records
        ):
            limitations.append(
                "A conflicting secondary operator observation is retained; GIS is the primary source."
            )
        estimate = Tariff(
            hourly_agorot=None,
            verified=False,
            source=record.source_url,
            currency="ILS",
            billing_unit="entry",
            entry_fee_agorot=amount,
            entry_valid_minutes=valid,
            free_stay_minutes=free_minutes,
            estimate_only=True,
            estimate_limitations=tuple(limitations),
        )
        return record, estimate

    if requested_record is not None:
        if requested_record.source_name == "Manual hourly estimate grid":
            return requested_record, _hourly_estimate_grid_tariff(requested_record)
        return None, None

    # Legacy official operator-published estimates remain a fallback only when
    # the caller did not explicitly pin an evidence version.
    candidates = [
        record
        for record in records
        if record.lot_id == lot_id
        and record.verification_status == "unverified"
        and record.operator_id is not None
    ]
    candidates.sort(
        key=lambda record: (
            _is_gis_source(record),
            record.collected_at,
            record.version,
        ),
        reverse=True,
    )
    for record in candidates:
        if not record.source_url.startswith("https://"):
            continue
        rules = record.rules
        hourly = [rule for rule in rules if rule.get("type") == "hourly_window"]
        fixed = [rule for rule in rules if rule.get("type") == "fixed_entry_window"]
        free = [rule for rule in rules if rule.get("type") == "free_stay"]
        if len(hourly) != 1 or len(fixed) != 1 or len(free) != 1 or len(rules) != 3:
            continue
        hour_rule, fixed_rule, free_rule = hourly[0], fixed[0], free[0]
        if (
            set(hour_rule)
            != {
                "type",
                "amount_agorot",
                "weekdays",
                "start_local",
                "end_local",
                "billing",
                "continues_after_end",
            }
            or set(fixed_rule)
            != {
                "type",
                "amount_agorot",
                "weekdays",
                "start_local",
                "end_local",
                "overnight",
                "valid_until_local",
            }
            or set(free_rule) != {"type", "minutes"}
            or hour_rule.get("billing") != "actual_minutes"
            or hour_rule.get("continues_after_end") is not True
            or fixed_rule.get("overnight") is not True
            or hour_rule.get("weekdays") != fixed_rule.get("weekdays")
            or hour_rule.get("weekdays") != [6, 0, 1, 2, 3]
            or hour_rule.get("start_local") != "07:00"
            or hour_rule.get("end_local") != "18:00"
            or fixed_rule.get("start_local") != "18:00"
            or fixed_rule.get("end_local") != "07:00"
            or fixed_rule.get("valid_until_local") != "07:00"
        ):
            continue
        hourly_amount = hour_rule.get("amount_agorot")
        entry_amount = fixed_rule.get("amount_agorot")
        free_minutes = free_rule.get("minutes")
        if any(
            not isinstance(v, int) or isinstance(v, bool) or v < 0
            for v in (hourly_amount, entry_amount, free_minutes)
        ):
            continue
        conflicts = any(
            other.lot_id == lot_id
            and other.verification_status == "unverified"
            and (other.source_url != record.source_url or other.source_name != record.source_name)
            and other.rules != record.rules
            for other in records
        )
        limitations = [
            "Published operator information is non-binding; entrance signage controls.",
            "Resident discounts are excluded because eligibility is unknown.",
            "Holiday calendars are not evaluated; this estimate applies only to the published weekday windows.",
        ]
        if conflicts:
            limitations.append("Conflicting undated municipal GIS tariff evidence is retained.")
        windows = (
            PricingWindow(
                weekdays=(6, 0, 1, 2, 3),
                start_minute=7 * 60,
                end_minute=18 * 60,
                hourly_agorot=cast(int, hourly_amount),
                continues_after_end=True,
            ),
            PricingWindow(
                weekdays=(6, 0, 1, 2, 3),
                start_minute=18 * 60,
                end_minute=7 * 60,
                fixed_entry_agorot=cast(int, entry_amount),
                overnight=True,
                stay_valid_until_window_end=True,
            ),
        )
        return record, Tariff(
            hourly_agorot=None,
            verified=False,
            source=record.source_url,
            currency="ILS",
            billing_unit="hour",
            free_stay_minutes=cast(int, free_minutes),
            estimate_only=True,
            pricing_windows=windows,
            estimate_limitations=tuple(limitations),
        )

    grid_candidates = [
        item
        for item in records
        if item.lot_id == lot_id
        and item.verification_status == "unverified"
        and item.source_name == "Manual hourly estimate grid"
        and item.raw_source_text.strip()
    ]
    if grid_candidates:
        latest_by_source: dict[tuple[str, str], ParkingTariff] = {}
        for item in grid_candidates:
            key = (item.source_name, item.source_url)
            previous = latest_by_source.get(key)
            if previous is None or (item.collected_at, item.version) > (
                previous.collected_at,
                previous.version,
            ):
                latest_by_source[key] = item
        signatures = {
            json.dumps((item.rules, item.discount_conditions), sort_keys=True)
            for item in latest_by_source.values()
        }
        if len(signatures) != 1:
            return None, None
        record = max(latest_by_source.values(), key=lambda item: (item.collected_at, item.version))
        estimate = _hourly_estimate_grid_tariff(record)
        if estimate is not None:
            return record, estimate
    return None, None


def _demo_tariff(record: ParkingTariff) -> Tariff | None:
    """Convert a demo tariff record (a single demo rule with hourly price and daily maximum) to a
    Tariff marked as demo. None when the record is not a valid demo tariff.
    """
    if len(record.rules) != 1 or record.rules[0].get("type") != DEMO_TARIFF_RULE:
        return None
    hourly = record.rules[0].get("hourly_agorot")
    daily_max = record.rules[0].get("daily_max_agorot")
    if not isinstance(hourly, int) or not isinstance(daily_max, int):
        return None
    return Tariff(
        hourly_agorot=hourly,
        daily_max_agorot=daily_max,
        source=record.source_url,
        currency="ILS",
        demo=True,
        estimate_limitations=("מחיר הדגמה בלבד, לא תעריף של חניון אמיתי.",),
    )


def _build_policy_estimate(record: ParkingTariff) -> Tariff | None:
    """Convert a pricing-policy-v2 tariff record to a Tariff with its policy rules and weekly
    schedule. None when the record is not exactly one such rule or its data has the wrong shape.
    """
    if len(record.rules) != 1:
        return None
    rule = record.rules[0]
    if rule.get("type") != "pricing_policy_v2":
        return None
    policy_rules = rule.get("policy_rules")
    policy_schedule = rule.get("policy_schedule")
    if not isinstance(policy_rules, dict) or not isinstance(policy_schedule, dict):
        return None
    if any(
        not isinstance(name, str) or not isinstance(value, dict)
        for name, value in policy_rules.items()
    ):
        return None
    if set(policy_schedule) != {"sun", "mon", "tue", "wed", "thu", "fri", "sat"}:
        return None
    if any(
        not isinstance(day, str) or not isinstance(windows, list)
        for day, windows in policy_schedule.items()
    ):
        return None
    return Tariff(
        hourly_agorot=None,
        verified=False,
        source=record.source_url,
        currency="ILS",
        estimate_only=True,
        policy_rules=cast(dict[str, dict[str, object]], policy_rules),
        policy_schedule=cast(dict[str, list[dict[str, str]]], policy_schedule),
        estimate_limitations=(
            "Pricing policy v2 is source-backed but not formally verified.",
            "Entrance signage and source applicability control.",
        ),
    )


def _hourly_estimate_grid_tariff(record: ParkingTariff) -> Tariff | None:
    """Read a tariff record that holds a derived price grid (prices for several hours) and turn it into
    an estimate-only Tariff.

    The grid is a calculation aid and is not treated as a real tariff rule. Returns None if the
    record does not have this shape.
    """
    if record.source_name != "Manual hourly estimate grid" or len(record.rules) != 1:
        return None
    rule = record.rules[0]
    required = {
        "type",
        "currency",
        "timezone",
        "duration_minutes",
        "amounts_agorot_by_local_hour",
        "status",
        "limitations",
    }
    optional = {"batch_id", "source_sha256", "estimate_method"}
    if not isinstance(rule, dict) or required - set(rule) or set(rule) - required - optional:
        return None
    amounts = rule.get("amounts_agorot_by_local_hour")
    limitations = rule.get("limitations")
    if (
        rule.get("type") != "hourly_estimate_grid"
        or rule.get("currency") != "ILS"
        or rule.get("timezone") != "Asia/Jerusalem"
        or rule.get("duration_minutes") != 60
        or rule.get("status") != "estimated"
        or not isinstance(amounts, list)
        or len(amounts) != 24
        or any(
            amount is not None
            and (not isinstance(amount, int) or isinstance(amount, bool) or amount < 0)
            for amount in amounts
        )
        or not isinstance(limitations, list)
        or not limitations
        or any(not isinstance(item, str) or not item.strip() for item in limitations)
        or ("batch_id" in rule and (not isinstance(rule["batch_id"], str) or not rule["batch_id"]))
        or (
            "source_sha256" in rule
            and (not isinstance(rule["source_sha256"], str) or len(rule["source_sha256"]) != 64)
        )
        or (
            "estimate_method" in rule
            and (not isinstance(rule["estimate_method"], str) or not rule["estimate_method"])
        )
    ):
        return None
    return Tariff(
        hourly_agorot=None,
        verified=False,
        source=record.source_url,
        currency="ILS",
        estimate_only=True,
        hourly_estimates_by_hour=tuple(amounts),
        estimate_limitations=tuple(limitations),
    )


def _gis_estimate_supported(record: ParkingTariff) -> bool:
    """True when the record's rules are a shape that can be priced from GIS data: an explicitly
    sourced free parking, or at most one free-stay rule plus exactly one hourly-increment or
    fixed-entry rule.
    """
    rules = record.rules
    if len(rules) == 1 and rules[0].get("type") == "free_parking":
        return _explicit_free_source(record, rules[0])
    free = [rule for rule in rules if rule.get("type") == "free_stay"]
    hourly = [rule for rule in rules if rule.get("type") == "first_hour_increment"]
    fixed = [rule for rule in rules if rule.get("type") == "fixed_entry"]
    if len(free) > 1 or len(hourly) + len(fixed) != 1 or len(rules) != len(free) + 1:
        return False
    if free and (
        not isinstance(free[0].get("minutes"), int)
        or isinstance(free[0].get("minutes"), bool)
        or cast(int, free[0]["minutes"]) < 0
        or set(free[0]) - {"type", "minutes"}
    ):
        return False
    rule = (hourly or fixed)[0]
    metadata = {"source_component", "source_components", "window_texts", "window_text"}
    if _has_calendar_window(rule):
        return False
    if hourly:
        return (
            not (
                set(rule)
                - metadata
                - {"type", "first_hour_agorot", "increment_minutes", "increment_agorot"}
            )
            and set(rule) - metadata
            == {"type", "first_hour_agorot", "increment_minutes", "increment_agorot"}
            and all(
                isinstance(rule.get(key), int)
                and not isinstance(rule.get(key), bool)
                and cast(int, rule[key]) >= 0
                for key in ("first_hour_agorot", "increment_minutes", "increment_agorot")
            )
            and 1 <= cast(int, rule["increment_minutes"]) <= 60
        )
    return (
        not (set(rule) - metadata - {"type", "amount_agorot", "valid_minutes"})
        and set(rule) - metadata == {"type", "amount_agorot", "valid_minutes"}
        and isinstance(rule.get("amount_agorot"), int)
        and not isinstance(rule.get("amount_agorot"), bool)
        and cast(int, rule["amount_agorot"]) >= 0
        and isinstance(rule.get("valid_minutes"), int)
        and not isinstance(rule.get("valid_minutes"), bool)
        and cast(int, rule["valid_minutes"]) > 0
    )


def _explicit_free_source(record: ParkingTariff, rule: dict[str, object]) -> bool:
    """True when a free-parking rule is backed by the published source text (exactly one source
    component that appears in the raw source fields).
    """
    components = rule.get("source_components")
    if (
        not isinstance(components, list)
        or len(components) != 1
        or not isinstance(components[0], str)
    ):
        return False
    source_fields = {
        key: value
        for line in (record.raw_source_text or "").splitlines()
        for key, separator, value in [line.partition("=")]
        if separator
    }
    source = source_fields.get(components[0], "")
    return bool(
        re.search(r"ללא\s+תשלום|חינם", source)
        and not re.search(r"\d+(?:[.,]\d{1,2})?\s*(?:₪|ש['\"]?ח|שח)", source)
        and not re.search(r"עד\s*\d+\s*דקות", source)
    )


_HEBREW_DAY = {"א": 6, "ב": 0, "ג": 1, "ד": 2, "ה": 3, "ו": 4, "ש": 5}
_WEEKDAY_RANGE_RE = re.compile(r"(?:בימים|ימים)\s*([אבגדהוש])(?:[׳'`\"״])?\s*[-–־]\s*([אבגדהוש])")
_TIME_RANGE_RE = re.compile(
    r"(?P<start>\d{1,2}:\d{2})(?:\s*(?:בבוקר|בערב|בלילה|אחר הצהריים))?\s*"
    r"(?:ועד|עד|[-–])\s*(?:(?:השעה|שעה)\s*)?(?P<end>\d{1,2}:\d{2})"
)
_FIRST_HOUR_TEXT_RE = re.compile(r"לשעה\s+ראשונה\s+או\s+חלק\s+ממנה")
_FIXED_ENTRY_TEXT_RE = re.compile(r"(?:כניסה\s+חד\s+פעמית|חד\s+פעמי)")
_SAME_DAY_FIXED_RE = re.compile(r"משעה\s*(\d{1,2}:\d{2})\s*כניסה\s+חד\s+פעמית")
_FRIDAY_SATURDAY_FIXED_RE = re.compile(
    r"(?:בימי\s+)?(?:יום\s+)?שישי\s*(?:,|ו)\s*(?:יום\s+)?שבת"
    r"|(?:^|[.\s‡])ו\s*[-–]\s*ש\s+כניסה\s+חד\s+פעמית"
)


def _clock_minute(value: str) -> int | None:
    """Convert "HH:MM" to minutes after midnight; None when it is not a valid time."""
    try:
        hour_text, minute_text = value.split(":", 1)
        hour, minute = int(hour_text), int(minute_text)
    except (ValueError, AttributeError):
        return None
    if not 0 <= hour < 24 or not 0 <= minute < 60:
        return None
    return hour * 60 + minute


def _weekday_span(start: str, end: str) -> tuple[int, ...] | None:
    """The weekdays from the start day to the end day, given as Hebrew day letters, with the week
    starting on Sunday. None for an unknown day or a span that wraps around the end of the week.
    """
    cycle = (6, 0, 1, 2, 3, 4, 5)
    if start not in _HEBREW_DAY or end not in _HEBREW_DAY:
        return None
    first, last = cycle.index(_HEBREW_DAY[start]), cycle.index(_HEBREW_DAY[end])
    if last < first:
        return None
    return cycle[first : last + 1]


_DAY_SELECTOR_RE = re.compile(
    r"(?:(?:בימים|ימים)\s*([אבגדהוש])(?:[׳'`\"״])?\s*[-–־]\s*([אבגדהוש])"
    r"|בימי\s*([אבגדהוש])(?:[׳'`\"״])?|שבת(?:\s+ו/או\s+חג)?)"
)


def _calendar_schedule_segments(source: str) -> list[tuple[tuple[int, ...], int, int]]:
    """Read explicit Hebrew weekday selectors and their following time range."""
    selectors = list(_DAY_SELECTOR_RE.finditer(source))
    segments: list[tuple[tuple[int, ...], int, int]] = []
    for index, selector in enumerate(selectors):
        end = selectors[index + 1].start() if index + 1 < len(selectors) else len(source)
        time_match = _TIME_RANGE_RE.search(source, selector.end(), end)
        if time_match is None:
            continue
        first_day, last_day, single_day = selector.groups()
        weekdays = (
            (_HEBREW_DAY[single_day],)
            if single_day
            else (5,)
            if "שבת" in selector.group(0)
            else _weekday_span(first_day, last_day)
        )
        start = _clock_minute(time_match.group("start"))
        finish = _clock_minute(time_match.group("end"))
        if weekdays and start is not None and finish is not None:
            segment = (weekdays, start, finish)
            if segment not in segments:
                segments.append(segment)
    return segments


def _build_gis_day_night_estimate(
    record: ParkingTariff, records: list[ParkingTariff] | None = None
) -> Tariff | None:
    """Build an estimate-only Tariff from a GIS tariff that clearly states different day and night
    prices on specific weekdays.

    It is used only when the text is explicit; anything unclear is not guessed. Returns None
    otherwise.
    """
    hourly_rules = [rule for rule in record.rules if rule.get("type") == "first_hour_increment"]
    fixed_rules = [rule for rule in record.rules if rule.get("type") == "fixed_entry"]
    free_rules = [rule for rule in record.rules if rule.get("type") == "free_stay"]
    if (
        len(hourly_rules) != 1
        or len(fixed_rules) > 1
        or len(free_rules) > 1
        or len(record.rules) != len(hourly_rules) + len(fixed_rules) + len(free_rules)
    ):
        return None

    hourly = hourly_rules[0]
    metadata = {"source_component", "source_components", "window_text", "window_texts"}
    if set(hourly) - metadata != {
        "type",
        "first_hour_agorot",
        "increment_minutes",
        "increment_agorot",
    }:
        return None
    first = hourly.get("first_hour_agorot")
    increment = hourly.get("increment_minutes")
    increment_amount = hourly.get("increment_agorot")
    if (
        any(
            not isinstance(v, int) or isinstance(v, bool) or v < 0
            for v in (first, increment_amount)
        )
        or not isinstance(increment, int)
        or isinstance(increment, bool)
        or not 1 <= increment <= 60
    ):
        return None

    hourly_components = hourly.get("source_components")
    if (
        not isinstance(hourly_components, list)
        or len(hourly_components) != 1
        or hourly_components[0] not in {"tariff_day_text", "tariff_day_window"}
    ):
        return None
    if fixed_rules:
        fixed = fixed_rules[0]
        fixed_components = fixed.get("source_components")
        amount = fixed.get("amount_agorot")
        if (
            set(fixed) - metadata != {"type", "amount_agorot"}
            or not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount < 0
            or not isinstance(fixed_components, list)
            or not fixed_components
            or len(fixed_components) != len(set(fixed_components))
            or any(
                component
                not in {
                    "tariff_day_text",
                    "tariff_day_window",
                    "tariff_night_text",
                    "tariff_night_window",
                }
                for component in fixed_components
            )
        ):
            return None
    else:
        amount = None
        fixed_components = []

    free_minutes = 0
    if free_rules:
        free = free_rules[0]
        free_minutes_value = free.get("minutes")
        if (
            set(free) != {"type", "minutes"}
            or not isinstance(free_minutes_value, int)
            or isinstance(free_minutes_value, bool)
            or free_minutes_value < 0
        ):
            return None
        free_minutes = free_minutes_value

    fields = {
        key: value
        for line in (record.raw_source_text or "").splitlines()
        for key, separator, value in [line.partition("=")]
        if separator
    }
    hourly_components = hourly.get("source_components")
    if not isinstance(hourly_components, list):
        hourly_components = [hourly.get("source_component")]
    day_source = " ".join(
        fields.get(key, "") for key in hourly_components if isinstance(key, str)
    ).strip()
    # Some GIS records put the hourly window in a separate linked field. Use
    # that text only when the price component itself does not contain a window.
    hourly_window_texts = hourly.get("window_texts", [])
    if not _TIME_RANGE_RE.search(day_source) and isinstance(hourly_window_texts, list):
        day_source = " ".join([day_source, *(str(value) for value in hourly_window_texts)]).strip()
    fixed_context = " ".join(fields.get(key, "") for key in fixed_components).strip()
    if not day_source:
        return None
    day_segments = _calendar_schedule_segments(day_source)
    night_segments = _calendar_schedule_segments(fixed_context)
    first_hour_text = _FIRST_HOUR_TEXT_RE.search(day_source)
    if not day_segments or first_hour_text is None:
        return None

    raw = record.raw_source_text or ""
    continues_after_end = bool(
        re.search(
            r"רכב\s+הנכנס\s+לפי\s+(?:מחירון|תעריף)\s+שעתי.*?" r"ישלם\s+לפי\s+תעריף\s+שעתי\s+ביציאה",
            raw,
            flags=re.DOTALL,
        )
    )
    day_by_weekday: dict[int, tuple[int, int]] = {}
    for weekdays, start_minute, end_minute in day_segments:
        if start_minute >= end_minute:
            return None
        for weekday in weekdays:
            if weekday in day_by_weekday:
                return None
            day_by_weekday[weekday] = (start_minute, end_minute)

    night_by_weekday: dict[int, tuple[int, int]] = {}
    for weekdays, start_minute, end_minute in night_segments:
        for weekday in weekdays:
            if weekday in night_by_weekday:
                return None
            night_by_weekday[weekday] = (start_minute, end_minute)

    windows: list[PricingWindow] = []
    for weekday, (start_minute, end_minute) in day_by_weekday.items():
        windows.append(
            PricingWindow(
                weekdays=(weekday,),
                start_minute=start_minute,
                end_minute=end_minute,
                first_hour_agorot=cast(int | None, first),
                billing_increment_minutes=increment,
                incremental_agorot=cast(int | None, increment_amount),
                continues_after_end=continues_after_end,
            )
        )
    limitations = [
        "Published municipal GIS tariff is an estimate; no effective date is published.",
        "Resident discounts are excluded unless profile eligibility is verified.",
        "Holiday calendars are not evaluated; only the explicit weekday schedule is priced.",
        "If the source does not define a day/night billing transition, a stay crossing that boundary is estimated at the entry-time tariff.",
    ]

    # Price fixed-entry windows only when the explicit source schedule bounds
    # both the weekday and exit time. Saturday's 07:00-07:00 is a full-day
    # interval; holidays are deliberately excluded because no holiday calendar
    # is part of this pricing contract.
    fixed_text = _FIXED_ENTRY_TEXT_RE.search(fixed_context)
    if amount is not None and fixed_text is not None:
        fixed_windows_added = 0
        for weekday, (start_minute, end_minute) in night_by_weekday.items():
            day = day_by_weekday.get(weekday)
            if day is not None:
                if end_minute != day[0] or start_minute != day[1] or start_minute <= end_minute:
                    continue
            elif end_minute > start_minute or (end_minute == start_minute and weekday != 5):
                continue
            windows.append(
                PricingWindow(
                    weekdays=(weekday,),
                    start_minute=start_minute,
                    end_minute=end_minute,
                    fixed_entry_agorot=amount,
                    overnight=True,
                )
            )
            fixed_windows_added += 1

        # A source that says "from HH:MM, one-time entry fee" without stating
        # the next tariff boundary is quoted only through the end of that same
        # local calendar day. This does not assume overnight validity.
        fixed_starts = {
            _clock_minute(match.group(1)) for match in _SAME_DAY_FIXED_RE.finditer(fixed_context)
        }
        for weekday, (_, day_end) in day_by_weekday.items():
            if day_end in fixed_starts and not any(
                window.weekdays == (weekday,) and window.fixed_entry_agorot is not None
                for window in windows
            ):
                windows.append(
                    PricingWindow(
                        weekdays=(weekday,),
                        start_minute=day_end,
                        end_minute=1439,
                        fixed_entry_agorot=amount,
                    )
                )
                fixed_windows_added += 1

        # Friday/Saturday is an explicit day selector in this source pattern.
        # Keep the estimate within the same calendar date so it cannot imply
        # that a fixed fee remains valid after a tariff-day transition.
        if _FRIDAY_SATURDAY_FIXED_RE.search(fixed_context):
            for weekday in (4, 5):
                if not any(
                    window.weekdays == (weekday,) and window.fixed_entry_agorot is not None
                    for window in windows
                ):
                    windows.append(
                        PricingWindow(
                            weekdays=(weekday,),
                            start_minute=0,
                            end_minute=1439,
                            fixed_entry_agorot=amount,
                        )
                    )
                    fixed_windows_added += 1

        explicit_times = [
            (_clock_minute(match.group("start")), _clock_minute(match.group("end")))
            for match in _TIME_RANGE_RE.finditer(fixed_context)
        ]
        for weekday, (day_start, day_end) in day_by_weekday.items():
            if any(
                window.weekdays == (weekday,) and window.fixed_entry_agorot is not None
                for window in windows
            ):
                continue
            # A fixed tariff field without day selectors can still be matched
            # safely when its explicitly written interval is exactly adjacent
            # to the hourly window and ends at its start on the next day.
            if (
                "למחרת" in fixed_context
                and (day_end, day_start) in explicit_times
                and day_end > day_start
            ):
                windows.append(
                    PricingWindow(
                        weekdays=(weekday,),
                        start_minute=day_end,
                        end_minute=day_start,
                        fixed_entry_agorot=amount,
                        overnight=True,
                    )
                )
                fixed_windows_added += 1
        if fixed_windows_added == 0:
            limitations.append(
                "The GIS fixed-entry amount has no unambiguous full validity interval and is not quoted."
            )
    elif amount is not None:
        limitations.append(
            "The GIS fixed-entry amount has no unambiguous full validity interval and is not quoted."
        )

    conflicts = any(
        other.lot_id == record.lot_id
        and other.verification_status == "unverified"
        and not _is_gis_source(other)
        and other.rules != record.rules
        for other in (records or [])
    )
    if conflicts:
        limitations.append(
            "A conflicting secondary operator observation is retained; GIS is the primary source."
        )
    return Tariff(
        hourly_agorot=None,
        verified=False,
        source=record.source_url,
        currency="ILS",
        free_stay_minutes=free_minutes,
        estimate_only=True,
        pricing_windows=tuple(windows),
        estimate_limitations=tuple(limitations),
    )


def _has_calendar_window(rule: dict[str, object]) -> bool:
    """True when the rule has a non-empty calendar window text (letters or digits)."""
    values = [rule.get("window_text", "")]
    windows = rule.get("window_texts", [])
    if isinstance(windows, list | tuple):
        values.extend(windows)
    return any(isinstance(value, str) and any(char.isalnum() for char in value) for value in values)


async def resolve_tariffs_for_stays(
    session: AsyncSession,
    stays: dict[str, tuple[datetime, datetime]],
) -> dict[str, tuple[Tariff, ParkingTariff | None]]:
    """Find the tariff for many lots at once, with one database query for all of them (used by the v2
    search).

    `stays` maps each lot id to its (arrival, exit) times. Returns a dictionary from lot id to
    (tariff, record), using the same rules as `resolve_tariff_for_stay`.
    """
    if not stays:
        return {}
    day_ranges = {lot_id: stay_dates(*stay) for lot_id, stay in stays.items()}
    first_day = min(start for start, _ in day_ranges.values())
    last_day = max(end for _, end in day_ranges.values())
    records = list(
        (
            await session.scalars(
                select(ParkingTariff).where(
                    ParkingTariff.lot_id.in_(tuple(stays)),
                    or_(
                        ParkingTariff.verification_status == "unverified",
                        and_(
                            ParkingTariff.verification_status == "verified",
                            ParkingTariff.effective_from <= last_day,
                            (
                                ParkingTariff.effective_until.is_(None)
                                | (ParkingTariff.effective_until >= first_day)
                            ),
                        ),
                    ),
                )
            )
        ).all()
    )
    records_by_lot: dict[str, list[ParkingTariff]] = {}
    for record in records:
        records_by_lot.setdefault(record.lot_id, []).append(record)
    return {
        lot_id: await resolve_tariff_for_stay(
            session,
            lot_id,
            arrival_at,
            exit_at,
            _records=records_by_lot.get(lot_id, []),
        )
        for lot_id, (arrival_at, exit_at) in stays.items()
    }
