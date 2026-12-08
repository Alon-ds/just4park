"""Legal source registry for appeals knowledge base.

Every legal claim served to users must trace back to a verified source in this
registry.  Unverified sources may be stored for review but must not be used
as authoritative evidence in generated appeals.
"""

from __future__ import annotations

import enum
import hashlib
from dataclasses import dataclass
from datetime import date


class VerificationStatus(enum.StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    SUPERSEDED = "superseded"
    CONFLICTING = "conflicting"


@dataclass(frozen=True)
class LegalSource:
    source_id: str
    authority: str
    url: str
    document_title: str
    legal_provision: str | None
    offense_category: str | None
    applicable_procedure: str | None
    effective_date: date | None
    expiration_date: date | None
    retrieved_at: date
    verified_at: date | None
    verification_status: VerificationStatus
    content_hash: str | None
    excerpt: str
    review_notes: str = ""


def _hash_content(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# Registry of verified legal sources.
# Only sources with verification_status == VERIFIED may be cited in appeals.
LEGAL_SOURCES: dict[str, LegalSource] = {}

_today = date(2026, 12, 7)

_sources = [
    LegalSource(
        source_id="tlv-cancel-page-2026",
        authority="tel_aviv",
        url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        document_title="Tel Aviv - Cancellation of Reports",
        legal_provision=None,
        offense_category="parking",
        applicable_procedure="cancellation_request",
        effective_date=None,
        expiration_date=None,
        retrieved_at=_today,
        verified_at=_today,
        verification_status=VerificationStatus.VERIFIED,
        content_hash=None,
        excerpt=(
            "Cancellation request within 30 days of receipt. "
            "Trial request within 90 days of receipt or 30 days after rejection."
        ),
        review_notes="Retrieved and cross-referenced with English tickets page.",
    ),
    LegalSource(
        source_id="tlv-tickets-en-2026",
        authority="tel_aviv",
        url="https://www.tel-aviv.gov.il/en/Live/Transportation/Pages/TicketsandTowing.aspx",
        document_title="Tickets and Towing - Tel Aviv-Yafo",
        legal_provision=None,
        offense_category="parking",
        applicable_procedure="cancellation_request",
        effective_date=None,
        expiration_date=None,
        retrieved_at=_today,
        verified_at=_today,
        verification_status=VerificationStatus.VERIFIED,
        content_hash=None,
        excerpt=(
            "Request to nullify within 30 days. "
            "Request for trial within 90 days. "
            "Payment within 90 days."
        ),
        review_notes="English page; binding text is Hebrew.",
    ),
    LegalSource(
        source_id="tlv-parking-page-2026",
        authority="tel_aviv",
        url="https://www.tel-aviv.gov.il/Residents/Transportation/Pages/Parking.aspx",
        document_title="Parking in Tel Aviv",
        legal_provision=None,
        offense_category="parking",
        applicable_procedure=None,
        effective_date=None,
        expiration_date=None,
        retrieved_at=_today,
        verified_at=_today,
        verification_status=VerificationStatus.VERIFIED,
        content_hash=None,
        excerpt="9 zones; citywide 08:00-19:00, center 08:00-21:00, Friday 08:00-17:00.",
        review_notes="Zones and hours verified. Fine amounts not on this page.",
    ),
    LegalSource(
        source_id="tlv-section72-codes",
        authority="tel_aviv",
        url="",
        document_title="Section 72 violation codes",
        legal_provision="Section 72",
        offense_category="parking",
        applicable_procedure=None,
        effective_date=None,
        expiration_date=None,
        retrieved_at=_today,
        verified_at=None,
        verification_status=VerificationStatus.UNVERIFIED,
        content_hash=None,
        excerpt="Section 72(a-h) commonly cited for parking violations.",
        review_notes="Widely referenced but no official source URL found on municipal site.",
    ),
    LegalSource(
        source_id="tlv-scooter-codes",
        authority="tel_aviv",
        url="",
        document_title="Sections 55-57 scooter violation codes",
        legal_provision="Sections 55-57",
        offense_category="scooter",
        applicable_procedure=None,
        effective_date=None,
        expiration_date=None,
        retrieved_at=_today,
        verified_at=None,
        verification_status=VerificationStatus.UNVERIFIED,
        content_hash=None,
        excerpt="Sections 55-57 cited for scooter/micro-mobility violations.",
        review_notes=(
            "Municipal page mentions different timelines for bike/scooter fines. "
            "Specific codes and procedures not independently verified."
        ),
    ),
]

for _s in _sources:
    LEGAL_SOURCES[_s.source_id] = _s


def get_verified_sources(authority: str, category: str | None = None) -> list[LegalSource]:
    """Return only verified sources for the given authority and optional category."""
    return [
        s
        for s in LEGAL_SOURCES.values()
        if s.authority == authority
        and s.verification_status == VerificationStatus.VERIFIED
        and (category is None or s.offense_category is None or s.offense_category == category)
    ]


def is_claim_verified(source_id: str) -> bool:
    src = LEGAL_SOURCES.get(source_id)
    return src is not None and src.verification_status == VerificationStatus.VERIFIED
