"""Parking-ticket appeals (PRD FR-15..FR-17). The system never submits: it fills the form in the
user's own browser and the user presses "send" themselves."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from services.shared.database import Base
from services.shared.models._enums import enum_values


class AppealStatus(enum.StrEnum):
    UPLOADED = "uploaded"  # file stored, extraction failed or pending
    EXTRACTED = "extracted"  # fields extracted, awaiting user review
    CONFIRMED = "confirmed"  # user reviewed/corrected the fields
    DRAFTED = "drafted"  # a draft exists, not yet approved
    APPROVED = "approved"  # user approved the current draft text
    # The form was opened and filled in the user's own browser; the user still presses "send".
    PENDING_USER_SUBMIT = "pending_user_submit"
    # The user reports pressing "send" and gives the confirmation number as evidence.
    # The system itself never submits, so there is no status that claims it did.
    SUBMITTED_BY_USER = "submitted_by_user"
    CANCELLED = "cancelled"


APPEAL_ACTIVE_UNIQUE = "uq_appeals_active_ticket"


class Appeal(Base):
    __tablename__ = "appeals"
    # One active appeal per (user, authority, ticket number); the DB refuses duplicates.
    __table_args__ = (
        Index(
            APPEAL_ACTIVE_UNIQUE,
            "user_id",
            "authority",
            "ticket_number",
            unique=True,
            postgresql_where=text(
                "status <> 'cancelled' AND ticket_number IS NOT NULL AND authority IS NOT NULL"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[AppealStatus] = mapped_column(
        Enum(AppealStatus, name="appeal_status", values_callable=enum_values),
        default=AppealStatus.UPLOADED,
    )
    ticket_number: Mapped[str | None] = mapped_column(String, default=None)
    authority: Mapped[str | None] = mapped_column(String, default=None)
    violation_date: Mapped[date | None] = mapped_column(Date, default=None)
    violation_reason: Mapped[str | None] = mapped_column(Text, default=None)
    # Per-field extraction result: {field: {"value", "confidence", "uncertain", "source"}}
    fields: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    extraction_ok: Mapped[bool] = mapped_column(default=False, server_default="false")
    original_fields: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    fine_type: Mapped[str | None] = mapped_column(String(30), default=None)
    classification_status: Mapped[str | None] = mapped_column(String(30), default=None)
    classification_method: Mapped[str | None] = mapped_column(String(20), default=None)
    classification_evidence: Mapped[list[str] | None] = mapped_column(JSONB, default=None)
    classification_conflicts: Mapped[list[str] | None] = mapped_column(JSONB, default=None)
    authority_key: Mapped[str | None] = mapped_column(String(50), default=None)
    authority_resolution_status: Mapped[str | None] = mapped_column(String(30), default=None)
    classified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    user_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    user_corrections: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    knowledge_base_version: Mapped[str | None] = mapped_column(String(50), default=None)
    procedure_rule_id: Mapped[str | None] = mapped_column(String(100), default=None)
    procedure_version: Mapped[str | None] = mapped_column(String(100), default=None)
    legal_source_version: Mapped[str | None] = mapped_column(String(50), default=None)
    processing_status: Mapped[str | None] = mapped_column(String(30), default=None)
    ground: Mapped[str | None] = mapped_column(String, default=None)
    user_facts: Mapped[str | None] = mapped_column(Text, default=None)
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    submit_idempotency_key: Mapped[str | None] = mapped_column(String, unique=True, default=None)
    autofill_target: Mapped[str | None] = mapped_column(String, default=None)  # demo | authority
    autofill_prepared_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    # Evidence for SUBMITTED_BY_USER: the confirmation number the authority's site showed the user.
    submission_reference: Mapped[str | None] = mapped_column(String, default=None)
    submitted_text_hash: Mapped[str | None] = mapped_column(String, default=None)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AppealDocument(Base):
    """The uploaded ticket file, encrypted at rest and purged after ``purge_after``."""

    __tablename__ = "appeal_documents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    appeal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("appeals.id"), index=True)
    content_type: Mapped[str] = mapped_column(String)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String)
    # Fernet ciphertext; NULL once deleted by the user or purged.
    ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary, default=None)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    purge_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class AppealDraft(Base):
    __tablename__ = "appeal_drafts"
    __table_args__ = (UniqueConstraint("appeal_id", "version", name="uq_appeal_drafts_version"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    appeal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("appeals.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(Text)
    text_hash: Mapped[str] = mapped_column(String)
    # [{"id", "title", "source", "quote"}]
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    edited_by_user: Mapped[bool] = mapped_column(default=False, server_default="false")
    is_obsolete: Mapped[bool] = mapped_column(default=False, server_default="false")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
