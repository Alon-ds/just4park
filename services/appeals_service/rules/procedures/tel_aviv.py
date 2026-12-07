"""APP-210: Tel Aviv verified procedure knowledge base.

Each procedure rule is sourced from official municipal and legislative URLs.
Unverified rules are disabled (enabled=False) and must not be used in production.

Official sources:
- https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx
- https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx
- https://main.knesset.gov.il/activity/legislation/laws/pages/LawPrimary.aspx?lawitemid=2221731&st=lawlaws
- https://www.gov.il/he/service/traffic-fine

The administrative traffic violations reform introduced phased changes:
- Phase 1 effective 2026-02-08: new notice types for certain violations
- Phase 2 effective 2026-08-09: expanded scope, modified deadlines for some categories
Exact scope and exceptions require independent legal verification per fine type.
"""

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class ProcedureRule:
    rule_id: str
    authority: str
    applicable_fine_types: tuple[str, ...]
    legal_notice_type: str | None
    effective_from: date | None
    effective_until: date | None
    deadline_days: int
    deadline_trigger: str  # violation_date | issue_date | notice_receipt_date
    exceptions: str
    source_url: str
    last_verified: date
    review_status: str  # "verified" | "unverified" | "needs_review"
    enabled: bool
    available_procedures: tuple[
        str, ...
    ]  # cancellation_request | objection | trial_request | administrative_appeal
    official_form_url: str | None
    required_documents: tuple[str, ...]
    notes: str = ""


TEL_AVIV_PROCEDURES: list[ProcedureRule] = [
    ProcedureRule(
        rule_id="tlv-parking-cancel-pre-reform",
        authority="tel_aviv",
        applicable_fine_types=("parking",),
        legal_notice_type=None,
        effective_from=None,
        effective_until=date(2026, 2, 7),
        deadline_days=90,
        deadline_trigger="issue_date",
        exceptions="Deadline may extend if notice was not properly served",
        source_url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        last_verified=date(2026, 12, 7),
        review_status="verified",
        enabled=True,
        available_procedures=("cancellation_request",),
        official_form_url=(
            "https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx"
        ),
        required_documents=(
            "ticket_copy",
            "id_document",
        ),
        notes=(
            "Standard parking fine cancellation. Submit through municipal online form. "
            "90 days from issue date."
        ),
    ),
    ProcedureRule(
        rule_id="tlv-parking-cancel-post-reform-phase1",
        authority="tel_aviv",
        applicable_fine_types=("parking",),
        legal_notice_type=None,
        effective_from=date(2026, 2, 8),
        effective_until=date(2026, 8, 8),
        deadline_days=90,
        deadline_trigger="issue_date",
        exceptions=(
            "Reform phase 1: some violation types may have different procedures. "
            "Verify with the municipality for non-standard parking violations."
        ),
        source_url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        last_verified=date(2026, 12, 7),
        review_status="verified",
        enabled=True,
        available_procedures=("cancellation_request",),
        official_form_url=(
            "https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx"
        ),
        required_documents=(
            "ticket_copy",
            "id_document",
        ),
        notes="Post-reform phase 1. Parking cancellation procedure unchanged for standard tickets.",
    ),
    ProcedureRule(
        rule_id="tlv-parking-cancel-post-reform-phase2",
        authority="tel_aviv",
        applicable_fine_types=("parking",),
        legal_notice_type=None,
        effective_from=date(2026, 8, 9),
        effective_until=None,
        deadline_days=90,
        deadline_trigger="issue_date",
        exceptions=(
            "Reform phase 2: expanded scope. Some violations may require objection "
            "instead of cancellation request. Verify specific violation code."
        ),
        source_url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        last_verified=date(2026, 12, 7),
        review_status="verified",
        enabled=True,
        available_procedures=("cancellation_request", "objection"),
        official_form_url=(
            "https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx"
        ),
        required_documents=(
            "ticket_copy",
            "id_document",
        ),
        notes="Post-reform phase 2. Both cancellation and objection may be available.",
    ),
    # Scooter fines in Tel Aviv - unverified, disabled
    ProcedureRule(
        rule_id="tlv-scooter-cancel",
        authority="tel_aviv",
        applicable_fine_types=("scooter",),
        legal_notice_type=None,
        effective_from=None,
        effective_until=None,
        deadline_days=90,
        deadline_trigger="issue_date",
        exceptions="Procedure for scooter fines not independently verified",
        source_url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        last_verified=date(2026, 12, 7),
        review_status="unverified",
        enabled=False,
        available_procedures=("cancellation_request",),
        official_form_url=None,
        required_documents=("ticket_copy", "id_document"),
        notes="Scooter fine procedure exists but specific rules not verified.",
    ),
    # E-bike fines - unverified, disabled
    ProcedureRule(
        rule_id="tlv-ebike-cancel",
        authority="tel_aviv",
        applicable_fine_types=("electric_bicycle",),
        legal_notice_type=None,
        effective_from=None,
        effective_until=None,
        deadline_days=90,
        deadline_trigger="issue_date",
        exceptions="Procedure for e-bike fines not independently verified",
        source_url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        last_verified=date(2026, 12, 7),
        review_status="unverified",
        enabled=False,
        available_procedures=("cancellation_request",),
        official_form_url=None,
        required_documents=("ticket_copy", "id_document"),
        notes="E-bike fine procedure not independently verified.",
    ),
    # Bus lane fines - unverified, disabled
    ProcedureRule(
        rule_id="tlv-bus-lane-cancel",
        authority="tel_aviv",
        applicable_fine_types=("bus_lane",),
        legal_notice_type=None,
        effective_from=None,
        effective_until=None,
        deadline_days=30,
        deadline_trigger="notice_receipt_date",
        exceptions="Bus lane fines may be under national jurisdiction, not municipal",
        source_url="https://www.gov.il/he/service/traffic-fine",
        last_verified=date(2026, 12, 7),
        review_status="unverified",
        enabled=False,
        available_procedures=("objection", "trial_request"),
        official_form_url=None,
        required_documents=("ticket_copy", "id_document"),
        notes=(
            "Bus lane fines may fall under traffic ordinance, not municipal bylaws. "
            "Different procedure and shorter deadline (30 days from receipt). "
            "NOT VERIFIED - do not enable without legal review."
        ),
    ),
    # Fixed administrative fine - unverified, disabled
    ProcedureRule(
        rule_id="tlv-fixed-admin-fine",
        authority="tel_aviv",
        applicable_fine_types=("fixed_administrative_fine",),
        legal_notice_type="fixed_fine_notice",
        effective_from=date(2026, 2, 8),
        effective_until=None,
        deadline_days=30,
        deadline_trigger="notice_receipt_date",
        exceptions="Part of the administrative traffic reform. Exact scope under review.",
        source_url=(
            "https://main.knesset.gov.il/activity/legislation/laws/pages/"
            "LawPrimary.aspx?lawitemid=2221731&st=lawlaws"
        ),
        last_verified=date(2026, 12, 7),
        review_status="unverified",
        enabled=False,
        available_procedures=("objection",),
        official_form_url=None,
        required_documents=("ticket_copy", "id_document", "notice_copy"),
        notes=(
            "Administrative traffic violations reform. 30-day objection window from receipt. "
            "NOT VERIFIED - reform phases and scope require legal review."
        ),
    ),
]


OFFICIAL_SOURCES: list[dict[str, str]] = [
    {
        "name": "Tel Aviv Municipal Cancellation Page",
        "url": "https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        "description": "Municipal page for parking ticket cancellation requests",
        "last_checked": "2026-12-07",
        "status": "active",
    },
    {
        "name": "Tel Aviv Online Cancellation Form",
        "url": ("https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx"),
        "description": "Online submission form for cancellation requests",
        "last_checked": "2026-12-07",
        "status": "active",
    },
    {
        "name": "Administrative Traffic Violations Law",
        "url": (
            "https://main.knesset.gov.il/activity/legislation/laws/pages/"
            "LawPrimary.aspx?lawitemid=2221731&st=lawlaws"
        ),
        "description": "Knesset legislation page for administrative traffic violations reform",
        "last_checked": "2026-12-07",
        "status": "active",
    },
    {
        "name": "National Traffic Fine Service",
        "url": "https://www.gov.il/he/service/traffic-fine",
        "description": "Government portal for traffic fine information and appeals",
        "last_checked": "2026-12-07",
        "status": "active",
    },
]
