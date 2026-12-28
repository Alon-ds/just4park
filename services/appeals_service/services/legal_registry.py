"""Versioned source catalog. Records remain inactive until counsel verifies applicability."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class LegalRecord:
    """A verified legal source: its official link, jurisdiction, the ticket category it covers, the
    dates it is in force, the section, when it was last verified, its review status, version and
    verified text.
    """

    source_id: str
    official_url: str
    jurisdiction: str
    supported_ticket_category: str
    effective_from: date | None
    effective_to: date | None
    section: str | None
    last_verified: date
    review_status: str
    version: int = 1
    verified_text: str | None = None


# URLs were checked against the issuing authority on 2026-12-09. This catalog is research
# metadata only: no source is activated as a legal rule or citation pending legal review.
LEGAL_REGISTRY: tuple[LegalRecord, ...] = (
    LegalRecord(
        "il-criminal-procedure-229",
        "https://fs.knesset.gov.il/12/law/12_lsr_210772.pdf",
        "Israel",
        "municipal_fine_notice",
        None,
        None,
        "229",
        date(2026, 12, 9),
        "pending_legal_review",
    ),
    LegalRecord(
        "il-traffic-ordinance",
        "https://main.knesset.gov.il/Activity/Legislation/Laws/Pages/LawPrimary.aspx?lawitemid=2000933",
        "Israel",
        "traffic_ticket",
        None,
        None,
        None,
        date(2026, 12, 9),
        "pending_legal_review",
    ),
    LegalRecord(
        "il-traffic-regulations",
        "https://www.gov.il/he/pages/traffic_regulations-10-2023",
        "Israel",
        "traffic_ticket",
        None,
        None,
        None,
        date(2026, 12, 9),
        "pending_legal_review",
    ),
    LegalRecord(
        "il-admin-traffic-violations-2024",
        "https://fs.knesset.gov.il/25/law/25_lsr_4271926.pdf",
        "Israel",
        "administrative_traffic_violation",
        None,
        None,
        None,
        date(2026, 12, 9),
        "pending_legal_review",
    ),
    LegalRecord(
        "tel-aviv-cancellation-procedure",
        "https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        "Tel Aviv-Yafo",
        "parking_or_public_transport_lane",
        None,
        None,
        None,
        date(2026, 12, 9),
        "pending_legal_review",
    ),
    LegalRecord(
        "tel-aviv-cancellation-forms",
        "https://www.tel-aviv.gov.il/About/Pages/CancelReportsforms.aspx",
        "Tel Aviv-Yafo",
        "municipal_ticket_route_index",
        None,
        None,
        None,
        date(2026, 12, 9),
        "pending_legal_review",
    ),
    LegalRecord(
        "tel-aviv-parking-bylaw-reference",
        "https://www.tel-aviv.gov.il/en/Live/Transportation/Pages/TicketsandTowing.aspx",
        "Tel Aviv-Yafo",
        "municipal_parking_ticket",
        None,
        None,
        None,
        date(2026, 12, 9),
        "pending_legal_review",
    ),
    LegalRecord(
        "prosecutor-digital-applications",
        "https://www.gov.il/BlobFolder/generalpage/adm-dep-stock-3/he/digital1.pdf",
        "Israel",
        "fine_notice_cancellation",
        None,
        None,
        None,
        date(2026, 12, 9),
        "pending_legal_review",
    ),
)


def active_records(*, category: str, on_date: date) -> list[LegalRecord]:
    """Fail closed: pending records are never presented as applicable law."""
    return [
        item
        for item in LEGAL_REGISTRY
        if item.review_status == "approved"
        and item.supported_ticket_category == category
        and item.effective_from is not None
        and item.effective_to is not None
        and item.effective_from <= on_date <= item.effective_to
    ]
