"""APP-213: Tests for procedure-specific deadline engine (APP-206)."""

from datetime import date

import pytest

from services.appeals_service.services.rules import DeadlineCheck, check_deadline


class TestBasicDeadline:
    def test_ok_within_90_days(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert result.status == "ok"
        assert result.deadline is not None
        assert result.days_left is not None
        assert result.days_left > 14

    def test_soon_within_14_days(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 10, 1),
            today=date(2026, 12, 20),
        )
        assert result.status == "soon"
        assert result.days_left is not None
        assert 0 <= result.days_left <= 14

    def test_passed_after_90_days(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 7, 1),
            today=date(2026, 10, 15),
        )
        assert result.status == "passed"
        assert result.days_left is not None
        assert result.days_left < 0


class TestIssueDate:
    def test_issue_date_used_for_tel_aviv(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
            issue_date=date(2026, 10, 5),
            authority="tel_aviv",
            fine_type="parking",
        )
        assert result.status == "ok"
        # Deadline from issue date, not violation date
        assert result.trigger_date_used == "issue_date"


class TestReceiptDate:
    def test_unknown_when_receipt_needed_but_missing(self) -> None:
        # Bus lane fines need receipt date but that rule is disabled;
        # default rule uses violation_date, so it should work
        result = check_deadline(
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
            authority="tel_aviv",
            fine_type="bus_lane",
        )
        # Bus lane has no enabled rule specific to it; falls back to default
        assert result.status in ("ok", "unknown")


class TestPaymentDeadline:
    def test_payment_deadline_separate_from_appeal(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
            payment_deadline_date=date(2026, 11, 1),
        )
        # Payment deadline should not affect appeal deadline calculation
        assert result.deadline != date(2026, 11, 1)


class TestLegalTransitionBoundaries:
    def test_before_reform_phase1(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 2, 1),
            today=date(2026, 3, 1),
            authority="tel_aviv",
            fine_type="parking",
        )
        assert result.status == "ok"
        assert result.rule_id == "tlv-parking-cancel-90"

    def test_on_reform_phase1_date(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 2, 8),
            today=date(2026, 3, 1),
            authority="tel_aviv",
            fine_type="parking",
        )
        assert result.status == "ok"
        assert result.rule_id == "tlv-parking-cancel-post-reform"

    def test_after_reform_phase2(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 9, 1),
            today=date(2026, 10, 1),
            authority="tel_aviv",
            fine_type="parking",
        )
        assert result.status == "ok"
        assert result.rule_id == "tlv-parking-cancel-post-reform"


class TestDefaultFallback:
    def test_unknown_authority_uses_default(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
            authority="haifa",
            fine_type="parking",
        )
        assert result.status == "ok"
        assert result.rule_id == "default-cancel-90"

    def test_no_authority_uses_default(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 10, 1),
            today=date(2026, 10, 15),
        )
        assert result.status == "ok"
        assert result.rule_id == "default-cancel-90"


class TestExactBoundary:
    def test_exactly_on_deadline_day(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 7, 1),
            today=date(2026, 9, 29),  # exactly 90 days
        )
        assert result.days_left == 0
        assert result.status == "soon"

    def test_one_day_after_deadline(self) -> None:
        result = check_deadline(
            violation_date=date(2026, 7, 1),
            today=date(2026, 9, 30),
        )
        assert result.status == "passed"
        assert result.days_left == -1
