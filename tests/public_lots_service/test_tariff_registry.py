"""Tests for the verified tariff registry (NEXT-012)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from services.public_lots_service.services import tariff_registry
from services.public_lots_service.services.pricing import calculate_price
from services.public_lots_service.services.tariff_registry import (
    RegistryEntry,
    TariffRules,
    is_verified,
    lookup,
    resolve_tariff,
)


class TestTariffRules:
    def test_valid_rules_instantiate(self) -> None:
        rules = TariffRules(billing_unit_minutes=60, hourly_rate_agorot=600)
        assert rules.billing_unit_minutes == 60
        assert rules.hourly_rate_agorot == 600

    def test_zero_billing_unit_raises(self) -> None:
        with pytest.raises(ValueError, match="billing_unit_minutes"):
            TariffRules(billing_unit_minutes=0, hourly_rate_agorot=600)

    def test_negative_billing_unit_raises(self) -> None:
        with pytest.raises(ValueError, match="billing_unit_minutes"):
            TariffRules(billing_unit_minutes=-1, hourly_rate_agorot=600)

    def test_negative_hourly_rate_raises(self) -> None:
        with pytest.raises(ValueError, match="hourly_rate_agorot"):
            TariffRules(billing_unit_minutes=60, hourly_rate_agorot=-1)

    def test_zero_hourly_rate_allowed(self) -> None:
        rules = TariffRules(billing_unit_minutes=60, hourly_rate_agorot=0)
        assert rules.hourly_rate_agorot == 0

    def test_night_rate_optional(self) -> None:
        rules = TariffRules(billing_unit_minutes=60, hourly_rate_agorot=500)
        assert rules.night_rate_agorot is None

    def test_shabbat_rate_optional(self) -> None:
        rules = TariffRules(billing_unit_minutes=60, hourly_rate_agorot=500)
        assert rules.shabbat_rate_agorot is None

    def test_free_first_minutes_default_zero(self) -> None:
        rules = TariffRules(billing_unit_minutes=60, hourly_rate_agorot=500)
        assert rules.free_first_minutes == 0


def test_placeholder_ids_are_not_verified() -> None:
    for lot_id in ("LOT_1", "LOT_2", "LOT_3"):
        assert lookup(lot_id, as_of=date(2026, 1, 1)) is None


@pytest.fixture
def entry(monkeypatch: pytest.MonkeyPatch) -> RegistryEntry:
    synthetic = RegistryEntry(
        lot_id="fixture",
        operator="Synthetic operator",
        source_description="Synthetic tariff",
        source_url="https://example.com/tariffs/fixture",
        effective_from=date(2026, 1, 1),
        effective_until=date(2026, 12, 31),
        rules=TariffRules(billing_unit_minutes=60, hourly_rate_agorot=700),
    )
    monkeypatch.setattr(tariff_registry, "_INDEX", {synthetic.lot_id: [synthetic]})
    return synthetic


def test_registry_returns_only_effective_entries(entry: RegistryEntry) -> None:
    assert not is_verified(entry.lot_id, as_of=date(2025, 12, 31))
    assert lookup(entry.lot_id, as_of=entry.effective_from) == entry
    assert lookup(entry.lot_id, as_of=entry.effective_until) == entry
    assert not is_verified(entry.lot_id, as_of=date(2027, 1, 1))
    assert not is_verified("unknown", as_of=entry.effective_from)


def test_source_requires_an_authoritative_url(entry: RegistryEntry) -> None:
    from dataclasses import replace

    with pytest.raises(ValueError, match="source URL"):
        replace(entry, source_url="descriptive label only")


def test_exact_tariff_cannot_extend_past_its_effective_dates(entry: RegistryEntry) -> None:
    # At Israel midnight the current verified tariff expires.
    arrival = datetime(2026, 12, 31, 20, tzinfo=UTC)
    cutoff = datetime(2026, 12, 31, 22, tzinfo=UTC)
    tariff, source = resolve_tariff(entry.lot_id, arrival, cutoff)
    assert source == entry
    assert calculate_price(duration_minutes=120, tariff=tariff).total_agorot == 1400

    tariff, source = resolve_tariff(entry.lot_id, arrival, datetime(2026, 12, 31, 23, tzinfo=UTC))
    assert source is None
    assert calculate_price(duration_minutes=180, tariff=tariff).status == "unavailable"


@pytest.mark.parametrize(
    "change_rules",
    [
        lambda rules: replace(rules, night_rate_agorot=300),
        lambda rules: replace(rules, shabbat_rate_agorot=500),
        lambda rules: replace(rules, free_first_minutes=15),
    ],
)
def test_unsupported_rate_rules_do_not_produce_exact_totals(
    entry: RegistryEntry,
    monkeypatch: pytest.MonkeyPatch,
    change_rules: Callable[[TariffRules], TariffRules],
) -> None:
    varied = replace(entry, rules=change_rules(entry.rules))
    monkeypatch.setattr(tariff_registry, "_INDEX", {varied.lot_id: [varied]})
    tariff, _ = resolve_tariff(
        varied.lot_id,
        datetime(2026, 6, 1, 8, tzinfo=UTC),
        datetime(2026, 6, 1, 9, tzinfo=UTC),
    )
    assert calculate_price(duration_minutes=60, tariff=tariff).status == "unavailable"
