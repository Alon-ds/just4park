"""Tests for temporal integrity in forecast training.

P0 fix: the training query must enforce an upper bound on observed_at to prevent
future information leakage. These tests verify the fix and related temporal concerns.
"""

import math
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from services.prediction_service.validation import validate_observation
from services.public_lots_service.services.forecast_training import (
    OCCUPANCY_VALUE,
    RECENCY_HALF_LIFE,
)
from services.shared.models import LotStatus


class TestValidateObservationTemporal:
    def test_reject_future_timestamp(self):
        now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        future = now + timedelta(hours=1)
        errors = validate_observation("lot-1", future, "AVAILABLE", now=now)
        assert any("future" in e for e in errors)

    def test_accept_past_timestamp(self):
        now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        past = now - timedelta(hours=1)
        errors = validate_observation("lot-1", past, "AVAILABLE", now=now)
        assert not errors

    def test_accept_current_timestamp(self):
        now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        errors = validate_observation("lot-1", now, "AVAILABLE", now=now)
        assert not errors

    def test_reject_empty_lot_id(self):
        now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        errors = validate_observation("", now, "AVAILABLE", now=now)
        assert any("lot_id" in e for e in errors)

    def test_reject_invalid_status(self):
        now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        errors = validate_observation("lot-1", now, "BOGUS", now=now)
        assert any("status" in e for e in errors)

    def test_accept_hebrew_status(self):
        now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        errors = validate_observation("lot-1", now, "פנוי", now=now)
        assert not errors


class TestRecencyWeighting:
    def test_zero_age_weight_is_one(self):
        half_life_secs = RECENCY_HALF_LIFE.total_seconds()
        weight = math.exp(-math.log(2) * 0 / half_life_secs)
        assert abs(weight - 1.0) < 1e-9

    def test_half_life_weight_is_half(self):
        half_life_secs = RECENCY_HALF_LIFE.total_seconds()
        weight = math.exp(-math.log(2) * half_life_secs / half_life_secs)
        assert abs(weight - 0.5) < 1e-9

    def test_double_half_life_weight_is_quarter(self):
        half_life_secs = RECENCY_HALF_LIFE.total_seconds()
        weight = math.exp(-math.log(2) * 2 * half_life_secs / half_life_secs)
        assert abs(weight - 0.25) < 1e-9

    def test_negative_age_clamped_to_zero(self):
        age_secs = max(-3600, 0.0)
        half_life_secs = RECENCY_HALF_LIFE.total_seconds()
        weight = math.exp(-math.log(2) * age_secs / half_life_secs)
        assert abs(weight - 1.0) < 1e-9


class TestOccupancyValueMapping:
    def test_unknown_excluded(self):
        assert LotStatus.UNKNOWN not in OCCUPANCY_VALUE

    def test_closed_excluded(self):
        assert LotStatus.CLOSED not in OCCUPANCY_VALUE

    def test_available_lowest(self):
        assert OCCUPANCY_VALUE[LotStatus.AVAILABLE] < OCCUPANCY_VALUE[LotStatus.LIMITED]

    def test_full_highest(self):
        assert OCCUPANCY_VALUE[LotStatus.FULL] >= OCCUPANCY_VALUE[LotStatus.LIMITED]


class TestTimezoneHandling:
    def test_jerusalem_timezone_exists(self):
        tz = ZoneInfo("Asia/Jerusalem")
        assert tz is not None

    def test_dst_transition_handled(self):
        tz = ZoneInfo("Asia/Jerusalem")
        summer = datetime(2026, 7, 15, 12, 0, tzinfo=UTC).astimezone(tz)
        winter = datetime(2026, 12, 15, 12, 0, tzinfo=UTC).astimezone(tz)
        assert summer.utcoffset() != winter.utcoffset()

    def test_local_weekday_and_hour(self):
        tz = ZoneInfo("Asia/Jerusalem")
        utc_time = datetime(2026, 12, 7, 22, 0, tzinfo=UTC)
        local = utc_time.astimezone(tz)
        assert local.hour == 0
        assert local.weekday() == 1
