from types import SimpleNamespace

import pytest

from services.appeals_service.services.appeals import authority_route_supported
from services.appeals_service.services.classification import (
    ClassificationStatus,
    TicketKind,
    classification_dict,
    classify_ticket,
)


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        ("parking ticket", TicketKind.PARKING),
        ("scooter ticket", TicketKind.SCOOTER),
        ("electric bike", TicketKind.E_BIKE),
        ("bus lane", TicketKind.BUS_LANE),
        ("municipal enforcement", TicketKind.MUNICIPAL),
        ("administrative fine", TicketKind.ADMINISTRATIVE_FINE),
    ],
)
def test_supported_families_are_labeled_without_procedure(evidence, expected) -> None:
    result = classify_ticket(document_text=evidence, authority="Tel Aviv")
    assert result.status is ClassificationStatus.CLASSIFIED
    assert result.kind is expected
    assert result.normalized_authority == "tel_aviv"
    assert result.legal_procedure is None


def test_unknown_and_unsupported_are_distinct() -> None:
    assert (
        classify_ticket(document_text="unrecognized notice").status is ClassificationStatus.UNKNOWN
    )
    unsupported = classify_ticket(document_text="court judgment")
    assert unsupported.status is ClassificationStatus.UNSUPPORTED
    assert unsupported.kind is TicketKind.UNSUPPORTED


def test_conflicting_family_and_authority_evidence_is_not_resolved() -> None:
    result = classify_ticket(
        document_text="parking ticket and bus lane ticket",
        authority="unknown authority",
    )
    assert result.status is ClassificationStatus.CONFLICT
    assert result.kind is TicketKind.UNKNOWN
    assert result.conflicts == ("multiple_ticket_families", "unknown_authority")


def test_serialized_contract_never_selects_legal_procedure() -> None:
    data = classification_dict(classify_ticket(document_text="דוח חניה"))
    assert data["legal_procedure"] is None
    assert data["kind"] == TicketKind.PARKING.value
    assert data["provenance"] == "deterministic_rules"
    assert data["uncertain"] is False
    assert data["supported"] is False


def test_tel_aviv_municipal_parking_is_the_only_supported_workflow() -> None:
    result = classify_ticket(document_text="דוח חניה", authority="Tel Aviv")
    assert result.supported is True
    assert result.evidence
    assert result.provenance == "deterministic_rules"


@pytest.mark.parametrize(
    ("reason", "kind"),
    [
        ("רכיבה על קורקינט חשמלי במדרכה", TicketKind.SCOOTER),
        ("רכיבה על קורקינטים חשמליים בשביל הולכי רגל", TicketKind.SCOOTER),
        ("רכיבה על קורקינט בשביל אופניים או בשביל הולכי רגל", TicketKind.SCOOTER),
        ("רכיבה על אופניים במדרכה", TicketKind.E_BIKE),
        ("דוח חניה", TicketKind.PARKING),
    ],
)
def test_tel_aviv_ticket_families_support_factual_drafts(reason, kind) -> None:
    result = classify_ticket(violation_reason=reason, authority="tel_aviv")
    assert result.kind is kind
    assert result.supported is True
    assert result.legal_procedure is None


def test_police_ticket_is_recognized_but_not_supported() -> None:
    result = classify_ticket(document_text="police-issued ticket", authority="משטרת ישראל")
    assert result.kind is TicketKind.POLICE
    assert result.status is ClassificationStatus.CONFLICT
    assert result.supported is False
    assert "unknown_authority" in result.conflicts


def test_authority_route_guard_accepts_only_tel_aviv_parking() -> None:
    municipal_parking = SimpleNamespace(
        authority="tel_aviv",
        fields={"violation_reason": {"value": "דוח חניה"}},
    )
    tel_aviv_police_ticket = SimpleNamespace(
        authority="tel_aviv",
        fields={"violation_reason": {"value": "דוח משטרה"}},
    )
    tel_aviv_scooter_ticket = SimpleNamespace(
        authority="tel_aviv",
        fields={"violation_reason": {"value": "רכיבה על קורקינט במדרכה"}},
    )

    assert authority_route_supported(municipal_parking) is True
    assert authority_route_supported(tel_aviv_police_ticket) is False
    assert authority_route_supported(tel_aviv_scooter_ticket) is False
