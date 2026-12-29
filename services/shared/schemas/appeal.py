import uuid
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from services.shared.schemas.booking import UTCDatetime

DISCLAIMER = (
    "Just4Park \u05dc\u05d0 \u05e9\u05d5\u05dc\u05d7\u05ea \u05d0\u05ea \u05d4\u05d1\u05e7\u05e9\u05d4 \u05d1\u05e9\u05de\u05da. \u05d4\u05de\u05e2\u05e8\u05db\u05ea \u05de\u05de\u05dc\u05d0\u05ea \u05d0\u05ea \u05d4\u05d8\u05d5\u05e4\u05e1 \u05d1\u05d3\u05e4\u05d3\u05e4\u05df \u05e9\u05dc\u05da, \u05d5\u05d0\u05ea\u05d4 \u05d1\u05d5\u05d3\u05e7 \u05d5\u05dc\u05d5\u05d7\u05e5 \u05e2\u05dc "
    "\u05e9\u05dc\u05d9\u05d7\u05d4 \u05d1\u05e2\u05e6\u05de\u05da. \u05d0\u05d9\u05df \u05d4\u05ea\u05d7\u05d9\u05d9\u05d1\u05d5\u05ea \u05e9\u05d4\u05d3\u05d5\u05d7 \u05d9\u05d1\u05d5\u05d8\u05dc, \u05d5\u05d4\u05ea\u05d5\u05db\u05df \u05d0\u05d9\u05e0\u05d5 \u05d9\u05d9\u05e2\u05d5\u05e5 \u05de\u05e9\u05e4\u05d8\u05d9."
)


class FieldOut(BaseModel):
    """One extracted ticket field in a response: its value, source, validation status and whether
    the extraction was unsure.
    """

    value: Any = None
    confidence: float | None
    uncertain: bool
    problem: str | None = None
    source: Literal["extracted", "user", "inferred_location"]
    validation_status: Literal[
        "valid",
        "low_confidence",
        "missing",
        "invalid",
        "conflicting",
        "inferred",
        "user_confirmed",
        "unsupported",
    ] = "missing"


class FieldsUpdate(BaseModel):
    """The user's reviewed values. Every field sent here counts as confirmed by the user."""

    ticket_number: str = Field(min_length=5, max_length=15, pattern=r"^\d+$")
    authority: str = Field(min_length=1, max_length=100)
    violation_date: date
    violation_time: str | None = Field(
        default=None,
        pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$",
    )
    violation_reason: str = Field(min_length=1, max_length=500)
    violation_code: str | None = Field(default=None, max_length=300)
    vehicle_plate: str | None = Field(default=None, max_length=20)
    location: str | None = Field(default=None, max_length=200)
    amount: str | None = Field(default=None, max_length=20)
    inspector_note: str | None = Field(default=None, max_length=2000)
    payment_deadline: date | None = None
    applicant_full_name: str | None = Field(default=None, max_length=100)
    applicant_id_number: str | None = Field(default=None, pattern=r"^\d{9}$")
    applicant_address: str | None = Field(default=None, max_length=255)
    vehicle_owner_name: str | None = Field(default=None, max_length=100)
    applicant_phone: str | None = Field(default=None, max_length=30)
    applicant_email: str | None = Field(default=None, max_length=255)

    @field_validator("applicant_id_number")
    @classmethod
    def validate_id_number(cls, value: str | None) -> str | None:
        """Check an Israeli identity number with its check digit; raises an error for an invalid
        number.
        """
        if value is None:
            return None
        checksum = sum(
            (int(digit) * (1 if index % 2 == 0 else 2)) // 10
            + (int(digit) * (1 if index % 2 == 0 else 2)) % 10
            for index, digit in enumerate(value)
        )
        if checksum % 10:
            raise ValueError("Invalid Israeli identity number")
        return value


class AnswersUpdate(BaseModel):
    """Request body to save the user's answers: the grounds, the facts, the evidence description
    and the answers to the questions.
    """

    ground: str | None = Field(default=None, min_length=1, max_length=50)
    grounds: list[str] = Field(default_factory=list, max_length=17)
    facts: str = Field(default="", max_length=2000)
    evidence: str = Field(default="", max_length=500)
    responses: dict[str, str] = Field(default_factory=dict)


class DraftEdit(BaseModel):
    """Request body to replace the current draft text with the user's edit."""

    body: str = Field(min_length=20, max_length=10000)


class DraftRevision(BaseModel):
    """Request body to rewrite a draft (improve, formal, strengthen or shorten); the draft id and
    text hash make sure the draft has not changed.
    """

    action: Literal["improve", "formal", "strengthen", "shorten"]
    draft_id: uuid.UUID
    text_hash: str = Field(min_length=64, max_length=64)


class DraftCreate(BaseModel):
    """Request body to create a draft, choosing how it is generated (deterministic or with the
    model).
    """

    provider: Literal["deterministic", "bedrock"] = "deterministic"


class ApproveRequest(BaseModel):
    """Request body to approve a draft: the draft id and the hash of its exact text."""

    draft_id: uuid.UUID
    text_hash: str = Field(min_length=64, max_length=64)


class AutofillRequest(BaseModel):
    """Request body to prepare the municipal form: which form, the text hash, the user's
    confirmation that they will press send themselves, and optional name and ID used only to
    fill the form (not stored).
    """

    notice_type: Literal["fine_notice", "fine_decision"] | None = None
    personal_confirmed: bool = False
    text_hash: str = Field(min_length=64, max_length=64)
    target: Literal["demo", "authority", "municipal"] = "demo"
    # "I approve opening the authority's form filled with this text; I will press send myself."
    confirm: bool
    # Used only to fill the form; never stored.
    full_name: str | None = Field(default=None, max_length=100)
    id_number: str | None = Field(default=None, pattern=r"^\d{5,9}$")


class MarkSubmittedRequest(BaseModel):
    """Request body to record that the user submitted the appeal: a key that makes a retry safe,
    the confirmation number the site showed, and the confirmation.
    """

    idempotency_key: str = Field(min_length=1, max_length=200)
    # Evidence: the confirmation number the authority's site showed after the user pressed send.
    confirmation_number: str = Field(min_length=3, max_length=64)
    confirm: bool


class RuleOut(BaseModel):
    """A legal rule or reference shown to the user: id, title, text and source."""

    id: str
    title: str
    text: str
    source: str


class QuestionOut(BaseModel):
    """A question the user should answer, and whether it blocks continuing."""

    key: str
    text: str
    blocking: bool


class DeadlineOut(BaseModel):
    """The appeal deadline, the days left, and whether it is fine, soon or passed."""

    deadline: date
    days_left: int
    status: Literal["ok", "soon", "passed"]


class QuestionnaireFieldOut(BaseModel):
    """One question of the grounds questionnaire: its label, input type (text, choice or date), the options, whether it is required, and the current answer."""

    key: str
    label: str
    input_type: Literal["text", "choice", "date"]
    options: list[str]
    required: bool
    value: str


class ReviewOut(BaseModel):
    """The review of an appeal before drafting: the deadline, the procedure route and the rules that apply, the questions and questionnaire to answer, warnings, and whether a draft can be created."""

    deadline: DeadlineOut | None
    route: RuleOut | None
    rules: list[RuleOut]
    questions: list[QuestionOut]
    questionnaire: list[QuestionnaireFieldOut]
    warnings: list[str]
    can_draft: bool


class CitationOut(BaseModel):
    """A legal source cited in a draft: its id, title, source and the quoted text."""

    id: str
    title: str
    source: str
    quote: str


class DraftOut(BaseModel):
    """A draft in a response: its text, hash, how it was generated, and whether it was approved."""

    id: uuid.UUID
    version: int
    body: str
    text_hash: str
    citations: list[CitationOut]
    edited_by_user: bool
    approved: bool
    unfilled_placeholders: list[str]
    generation_metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentOut(BaseModel):
    """The stored ticket file: content type, size, when it was uploaded, when it will be purged, and whether it was already deleted."""

    content_type: str
    size_bytes: int
    uploaded_at: UTCDatetime
    purge_after: UTCDatetime
    deleted: bool


class EvidenceDocumentOut(BaseModel):
    """An evidence file of an appeal: its id, content type, size, upload and purge times, and whether it was deleted."""

    id: uuid.UUID
    content_type: str
    size_bytes: int
    uploaded_at: UTCDatetime
    purge_after: UTCDatetime
    deleted: bool


class TicketClassificationOut(BaseModel):
    """The classification of the ticket, made by fixed rules: the status, the kind (regular parking, scooter, electric bicycle, bus lane, municipal enforcement and others), the candidates and conflicts found, the evidence, and whether the kind is supported."""

    status: Literal["classified", "unknown", "unsupported", "conflict"]
    kind: Literal[
        "regular_parking_ticket",
        "scooter_ticket",
        "electric_bicycle_ticket",
        "public_transportation_lane_ticket",
        "municipal_enforcement_ticket",
        "administrative_fine",
        "police_ticket",
        "unknown",
        "unsupported",
    ]
    candidates: list[str]
    normalized_authority: str | None
    conflicts: list[str]
    evidence: list[str]
    provenance: Literal["deterministic_rules"]
    uncertain: bool
    supported: bool
    legal_procedure: None = None


class AppealOut(BaseModel):
    """The full appeal in a response: status, fields, grounds, draft, evidence, deadline, questions
    and submission record.
    """

    id: uuid.UUID
    status: str
    fields: dict[str, FieldOut]
    classification: TicketClassificationOut | None = None
    ground: str | None
    grounds: list[str] = Field(default_factory=list)
    facts: str | None
    evidence: str | None
    responses: dict[str, str]
    case_summary: str
    review: ReviewOut
    draft: DraftOut | None
    document: DocumentOut | None
    evidence_documents: list[EvidenceDocumentOut]
    extraction_ok: bool
    autofill_target: str | None
    autofill_sites: list[str]
    submission_reference: str | None
    submitted_at: UTCDatetime | None
    created_at: UTCDatetime
    disclaimer: str = DISCLAIMER


class AppealSummary(BaseModel):
    """A short appeal entry for the list: id, status, ticket number, authority, violation date, creation time and the submission reference."""

    id: uuid.UUID
    status: str
    ticket_number: str | None
    authority: str | None
    violation_date: date | None
    created_at: UTCDatetime
    submission_reference: str | None


class Option(BaseModel):
    """A choice offered to the user, with a key and a label."""

    key: str
    label: str


class AppealsMeta(BaseModel):
    """Static data for the appeals screen: the grounds and the authorities to choose from, how drafts are generated, and the disclaimer text."""

    grounds: list[Option]
    authorities: list[Option]
    drafting_provider: Literal["deterministic", "bedrock"] = "deterministic"
    disclaimer: str = DISCLAIMER
