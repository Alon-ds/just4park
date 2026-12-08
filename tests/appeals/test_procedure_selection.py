"""Tests for procedure selection engine."""

from datetime import date

from services.appeals_service.services.classification import (
    MUNICIPAL_ENFORCEMENT,
    PARKING,
    SCOOTER,
    UNKNOWN,
    UNSUPPORTED,
    Classification,
    ClassificationStatus,
)
from services.appeals_service.services.procedure import (
    PROCEDURE_RULES,
    ProcedureType,
    SelectionStatus,
    select_procedure,
)

TODAY = date(2026, 12, 8)


def _cls(
    fine_type: str = PARKING,
    status: ClassificationStatus = ClassificationStatus.CLASSIFIED,
    method: str = "code",
) -> Classification:
    return Classification(fine_type=fine_type, status=status, method=method)


class TestSelectProcedure:
    def test_parking_tlv_with_receipt_selects_cancellation(self):
        receipt = date(2026, 11, 20)
        sel = select_procedure(_cls(), "tel_aviv", receipt, TODAY)
        assert sel.status == SelectionStatus.SELECTED
        assert sel.procedure is not None
        assert sel.procedure.procedure_type == ProcedureType.CANCELLATION_REQUEST
        assert sel.procedure.deadline_days == 30
        assert sel.deadline is not None
        assert sel.deadline.status == "soon"

    def test_parking_tlv_no_receipt_needs_receipt_date(self):
        sel = select_procedure(_cls(), "tel_aviv", None, TODAY)
        assert sel.status == SelectionStatus.NEEDS_RECEIPT_DATE
        assert sel.procedure is not None

    def test_parking_tlv_expired_cancellation_selects_trial(self):
        receipt = date(2026, 10, 1)
        sel = select_procedure(_cls(), "tel_aviv", receipt, TODAY)
        assert sel.status == SelectionStatus.SELECTED
        assert sel.procedure is not None
        assert sel.procedure.procedure_type == ProcedureType.TRIAL_REQUEST
        assert sel.procedure.deadline_days == 90

    def test_parking_tlv_both_expired(self):
        receipt = date(2026, 6, 1)
        sel = select_procedure(_cls(), "tel_aviv", receipt, TODAY)
        assert sel.status == SelectionStatus.SELECTED
        assert sel.deadline is not None
        assert sel.deadline.status == "passed"

    def test_unknown_type_returns_unknown(self):
        sel = select_procedure(
            _cls(fine_type=UNKNOWN, status=ClassificationStatus.UNKNOWN), "tel_aviv", None, TODAY
        )
        assert sel.status == SelectionStatus.UNKNOWN_TYPE

    def test_unsupported_type(self):
        sel = select_procedure(
            _cls(fine_type=UNSUPPORTED, status=ClassificationStatus.UNSUPPORTED),
            "tel_aviv",
            None,
            TODAY,
        )
        assert sel.status == SelectionStatus.UNSUPPORTED_TYPE

    def test_ambiguous_requires_confirmation(self):
        sel = select_procedure(_cls(status=ClassificationStatus.AMBIGUOUS), "tel_aviv", None, TODAY)
        assert sel.status == SelectionStatus.UNKNOWN_TYPE

    def test_no_authority_no_procedure(self):
        sel = select_procedure(_cls(), None, date(2026, 12, 1), TODAY)
        assert sel.status == SelectionStatus.NO_VERIFIED_PROCEDURE

    def test_scooter_no_verified_procedure(self):
        sel = select_procedure(_cls(fine_type=SCOOTER), "tel_aviv", date(2026, 12, 1), TODAY)
        assert sel.status == SelectionStatus.NO_VERIFIED_PROCEDURE

    def test_municipal_no_verified_procedure(self):
        sel = select_procedure(
            _cls(fine_type=MUNICIPAL_ENFORCEMENT), "tel_aviv", date(2026, 12, 1), TODAY
        )
        assert sel.status == SelectionStatus.NO_VERIFIED_PROCEDURE

    def test_unknown_authority_no_procedure(self):
        sel = select_procedure(_cls(), "beer_sheva", date(2026, 12, 1), TODAY)
        assert sel.status == SelectionStatus.NO_VERIFIED_PROCEDURE

    def test_deadline_soon(self):
        receipt = date(2026, 11, 15)
        sel = select_procedure(_cls(), "tel_aviv", receipt, TODAY)
        assert sel.status == SelectionStatus.SELECTED
        assert sel.deadline is not None
        assert sel.deadline.status == "soon"
        assert sel.deadline.days_left is not None
        assert sel.deadline.days_left <= 14

    def test_alternatives_populated(self):
        sel = select_procedure(_cls(), "tel_aviv", date(2026, 12, 1), TODAY)
        assert sel.alternatives

    def test_procedure_rules_registry(self):
        assert "tlv-parking-cancel-30d" in PROCEDURE_RULES
        assert "tlv-parking-trial-90d" in PROCEDURE_RULES
