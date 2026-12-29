import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Response, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from services.appeals_service.services import appeals as svc
from services.appeals_service.services import drafting, storage
from services.appeals_service.services import evidence as evidence_svc
from services.appeals_service.services.autofill import PROFILES
from services.appeals_service.services.classification import classification_dict, classify_ticket
from services.appeals_service.services.rules import (
    AUTHORITIES,
    GROUNDS,
    location_identifies_tel_aviv,
    normalize_authority,
)
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import NOT_FOUND, AppError
from services.shared.models import Appeal, User
from services.shared.models.appeal import AppealStatus
from services.shared.schemas.appeal import (
    AnswersUpdate,
    AppealOut,
    AppealsMeta,
    AppealSummary,
    ApproveRequest,
    AutofillRequest,
    DeadlineOut,
    DocumentOut,
    DraftCreate,
    DraftEdit,
    DraftOut,
    DraftRevision,
    EvidenceDocumentOut,
    FieldOut,
    FieldsUpdate,
    MarkSubmittedRequest,
    Option,
    QuestionnaireFieldOut,
    QuestionOut,
    ReviewOut,
    RuleOut,
)

router = APIRouter(prefix="/v1/appeals", tags=["appeals"])


def _rule(r: object) -> RuleOut:
    """Convert a rule to the response."""
    return RuleOut(id=r.id, title=r.title, text=r.text, source=r.source)  # type: ignore[attr-defined]


def _field_out(data: dict[str, Any], *, conflicting: bool = False) -> FieldOut:
    """Convert a ticket field to the response, with its display status: conflicting, confirmed by
    the user, inferred from the location, or the validation status.
    """
    value = data.get("value")
    source = data.get("source")
    problem = data.get("problem")
    if conflicting:
        status = "conflicting"
    elif source == "user":
        status = "user_confirmed"
    elif source == "inferred_location":
        status = "inferred"
    elif value is None:
        status = "missing"
    elif problem == "unknown_authority":
        status = "unsupported"
    elif problem:
        status = "invalid"
    elif data.get("uncertain"):
        status = "low_confidence"
    else:
        status = "valid"
    return FieldOut(**data, validation_status=status)


async def _out(session: AsyncSession, appeal: Appeal) -> AppealOut:
    """Build the full appeal response: the fields, the review for the current status, the draft,
    the stored file and evidence files, and the submission record.
    """
    status = getattr(appeal.status, "value", appeal.status)
    if status not in {
        "confirmed",
        "drafted",
        "approved",
        "pending_user_submit",
        "submitted_by_user",
        "cancelled",
    } and svc.apply_location_authority_rule(appeal):
        await session.commit()
        await session.refresh(appeal)
    rv = svc.review_for(appeal)
    fields = appeal.fields or {}
    authority_value = (fields.get("authority") or {}).get("value")
    reason_value = (fields.get("violation_reason") or {}).get("value")
    classification = classify_ticket(
        authority=authority_value if isinstance(authority_value, str) else None,
        violation_reason=reason_value if isinstance(reason_value, str) else None,
        offense_code=((fields.get("violation_code") or {}).get("value") or None),
        inspector_note=((fields.get("inspector_note") or {}).get("value") or None),
        location=((fields.get("location") or {}).get("value") or None),
    )
    location_value = (fields.get("location") or {}).get("value")
    issuer_key = normalize_authority(authority_value if isinstance(authority_value, str) else None)
    location_conflict = bool(
        isinstance(location_value, str)
        and location_identifies_tel_aviv(location_value)
        and isinstance(authority_value, str)
        and authority_value.strip()
        and issuer_key != "tel_aviv"
    )
    warnings = list(rv.warnings)
    applicant_name = (fields.get("applicant_full_name") or {}).get("value")
    owner_name = (fields.get("vehicle_owner_name") or {}).get("value")
    if (
        isinstance(applicant_name, str)
        and isinstance(owner_name, str)
        and applicant_name.strip()
        and owner_name.strip()
        and applicant_name.strip() != owner_name.strip()
    ):
        warnings.append("applicant_owner_mismatch")
    if location_conflict and "authority_location_conflict" not in warnings:
        warnings.append("authority_location_conflict")
    draft = await svc.current_draft(session, appeal.id)
    if appeal.status == AppealStatus.CONFIRMED or not svc.draft_matches_facts(appeal, draft):
        draft = None
    doc = await svc.get_document(session, appeal.id)
    evidence_documents = await evidence_svc.list_for_appeal(session, appeal.id)
    return AppealOut(
        id=appeal.id,
        status=status,
        fields={
            k: _field_out(v, conflicting=k == "authority" and location_conflict)
            for k, v in fields.items()
        },
        classification=classification_dict(classification),
        ground=appeal.ground,
        grounds=(appeal.answers or {}).get("grounds", [appeal.ground] if appeal.ground else []),
        facts=appeal.user_facts,
        evidence=(appeal.answers or {}).get("evidence"),
        responses=(appeal.answers or {}).get("responses", {}),
        case_summary=drafting.case_summary(
            appeal.user_facts,
            (appeal.answers or {}).get("responses", {})
            if classification.kind.value == "regular_parking_ticket"
            else {},
        ),
        review=ReviewOut(
            deadline=DeadlineOut(
                deadline=rv.deadline.deadline,
                days_left=rv.deadline.days_left,
                status=rv.deadline.status,  # type: ignore[arg-type]
            )
            if rv.deadline
            else None,
            route=_rule(rv.route) if rv.route else None,
            rules=[_rule(r) for r in rv.rules],
            questions=[QuestionOut(**q.__dict__) for q in rv.questions],
            questionnaire=[QuestionnaireFieldOut(**q.__dict__) for q in rv.questionnaire],
            warnings=warnings,
            can_draft=rv.can_draft,
        ),
        draft=DraftOut(
            id=draft.id,
            version=draft.version,
            body=draft.body,
            text_hash=draft.text_hash,
            citations=draft.citations,  # type: ignore[arg-type]
            edited_by_user=draft.edited_by_user,
            approved=draft.approved_at is not None,
            unfilled_placeholders=drafting.unfilled_placeholders(draft.body),
            generation_metadata=draft.generation_metadata or {},
        )
        if draft
        else None,
        document=DocumentOut(
            content_type=doc.content_type,
            size_bytes=doc.size_bytes,
            uploaded_at=doc.uploaded_at,
            purge_after=doc.purge_after,
            deleted=doc.ciphertext is None,
        )
        if doc
        else None,
        evidence_documents=[
            EvidenceDocumentOut(
                id=item.id,
                content_type=item.content_type,
                size_bytes=item.size_bytes,
                uploaded_at=item.uploaded_at,
                purge_after=item.purge_after,
                deleted=item.ciphertext is None,
            )
            for item in evidence_documents
        ],
        extraction_ok=appeal.extraction_ok,
        autofill_target=appeal.autofill_target,
        autofill_sites=["demo"]
        + (
            ["authority"]
            if appeal.authority in PROFILES and svc.authority_route_supported(appeal)
            else []
        )
        + (
            ["municipal"]
            if appeal.authority == "tel_aviv" and classification.kind.value == "scooter_ticket"
            else []
        ),
        submission_reference=appeal.submission_reference,
        submitted_at=appeal.submitted_at,
        created_at=appeal.created_at,
    )


@router.get("/meta", response_model=AppealsMeta)
async def meta() -> AppealsMeta:
    """The static data of the appeals screen: the grounds, the supported authorities, and whether
    drafting uses the model or templates.
    """
    return AppealsMeta(
        grounds=[Option(key=g.key, label=g.label) for g in GROUNDS.values()],
        authorities=[Option(key="tel_aviv", label=AUTHORITIES["tel_aviv"].name)],
        drafting_provider=(
            "bedrock"
            if settings.APPEALS_BEDROCK_DRAFTING_ENABLED
            and settings.APPEALS_DRAFTING_PROVIDER == "bedrock"
            else "deterministic"
        ),
    )


_DEMO_FORM = Path(__file__).resolve().parent.parent / "static" / "demo_form.html"


@router.get("/demo-form", response_class=HTMLResponse, include_in_schema=False)
async def demo_form() -> HTMLResponse:
    """A stand-in appeal form for demos (clearly labelled; not any authority's site)."""
    return HTMLResponse(_DEMO_FORM.read_text(encoding="utf-8"))


@router.post("", response_model=AppealOut, status_code=201)
async def upload(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Upload a ticket (image or PDF) and create an appeal from it."""
    data = await file.read(storage.MAX_BYTES + 1)
    appeal = await svc.create_from_upload(session, user.id, file.content_type or "", data)
    await session.refresh(appeal)
    return await _out(session, appeal)


@router.get("", response_model=list[AppealSummary])
async def list_mine(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> list[AppealSummary]:
    """The signed-in user's appeals, newest first."""
    return [
        AppealSummary(
            id=a.id,
            status=a.status.value,
            ticket_number=a.ticket_number,
            authority=a.authority,
            violation_date=a.violation_date,
            created_at=a.created_at,
            submission_reference=a.submission_reference,
        )
        for a in await svc.list_mine(session, user.id)
    ]


@router.get("/{appeal_id}", response_model=AppealOut)
async def get_appeal(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """One appeal of the user."""
    return await _out(session, await svc.get_owned(session, user.id, appeal_id))


@router.get("/{appeal_id}/evidence", response_model=list[EvidenceDocumentOut])
async def list_evidence(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[EvidenceDocumentOut]:
    """The evidence files of an appeal."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    documents = await evidence_svc.list_for_appeal(session, appeal.id)
    return [
        EvidenceDocumentOut(
            id=document.id,
            content_type=document.content_type,
            size_bytes=document.size_bytes,
            uploaded_at=document.uploaded_at,
            purge_after=document.purge_after,
            deleted=document.ciphertext is None,
        )
        for document in documents
    ]


@router.post("/{appeal_id}/evidence", response_model=EvidenceDocumentOut, status_code=201)
async def upload_evidence(
    appeal_id: uuid.UUID,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> EvidenceDocumentOut:
    """Attach an evidence file to an appeal."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    data = await file.read(storage.MAX_BYTES + 1)
    document = await evidence_svc.add(
        session,
        appeal.id,
        (file.content_type or "application/octet-stream").split(";", 1)[0].strip().lower(),
        data,
    )
    return EvidenceDocumentOut(
        id=document.id,
        content_type=document.content_type,
        size_bytes=document.size_bytes,
        uploaded_at=document.uploaded_at,
        purge_after=document.purge_after,
        deleted=False,
    )


@router.get("/{appeal_id}/evidence/{document_id}")
async def get_evidence(
    appeal_id: uuid.UUID,
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Download an evidence file; 404 when it does not exist or was deleted."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    document = await evidence_svc.get(session, appeal.id, document_id)
    if document is None or document.ciphertext is None:
        raise AppError(NOT_FOUND, "Evidence document not found", 404)
    return Response(
        content=storage.decrypt(document.ciphertext),
        media_type=document.content_type,
        headers={"Content-Disposition": "attachment"},
    )


@router.delete("/{appeal_id}/evidence/{document_id}", status_code=204)
async def delete_evidence(
    appeal_id: uuid.UUID,
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Delete an evidence file (204)."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    document = await evidence_svc.get(session, appeal.id, document_id)
    if document is None or document.ciphertext is None:
        raise AppError(NOT_FOUND, "Evidence document not found", 404)
    await evidence_svc.delete(session, document)
    return Response(status_code=204)


@router.put("/{appeal_id}/fields", response_model=AppealOut)
async def put_fields(
    appeal_id: uuid.UUID,
    body: FieldsUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Save the corrected ticket fields."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await _out(session, await svc.update_fields(session, appeal, body))


@router.post("/{appeal_id}/extract", response_model=AppealOut)
async def retry_extraction(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Read the ticket fields again."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await _out(session, await svc.retry_extraction(session, appeal))


@router.put("/{appeal_id}/answers", response_model=AppealOut)
async def put_answers(
    appeal_id: uuid.UUID,
    body: AnswersUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Save the grounds, facts, evidence description and questionnaire answers."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await _out(session, await svc.update_answers(session, appeal, body))


@router.post("/{appeal_id}/drafts", response_model=AppealOut, status_code=201)
async def create_draft(
    appeal_id: uuid.UUID,
    body: DraftCreate | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Create a draft of the appeal, with a template or with the model (default is a template)."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    await svc.generate_draft(session, appeal, provider=(body.provider if body else "deterministic"))
    return await _out(session, appeal)


@router.put("/{appeal_id}/drafts/current", response_model=AppealOut)
async def edit_draft(
    appeal_id: uuid.UUID,
    body: DraftEdit,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Replace the draft with the user's edited text."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    await svc.edit_draft(session, appeal, body.body)
    return await _out(session, appeal)


@router.post("/{appeal_id}/drafts/revise", response_model=AppealOut, status_code=201)
async def revise_draft(
    appeal_id: uuid.UUID,
    body: DraftRevision,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Rewrite the current draft (improve, formal, strengthen or shorten)."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    await svc.revise_draft(session, appeal, body.action, body.draft_id, body.text_hash)
    return await _out(session, appeal)


@router.post("/{appeal_id}/approve", response_model=AppealOut)
async def approve(
    appeal_id: uuid.UUID,
    body: ApproveRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Approve the exact draft text for submission."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    await svc.approve(session, appeal, body.draft_id, body.text_hash)
    return await _out(session, appeal)


@router.post("/{appeal_id}/autofill")
async def autofill_package(
    appeal_id: uuid.UUID,
    body: AutofillRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Package for ``scripts/appeals/appeal_autofill.py``, run on the user's own computer. Nothing is sent
    to any authority from here."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await svc.prepare_autofill(
        session,
        appeal,
        text_hash=body.text_hash,
        target=body.target,
        confirm=body.confirm,
        full_name=body.full_name,
        id_number=body.id_number,
        notice_type=body.notice_type,
        personal_confirmed=body.personal_confirmed,
    )


@router.post("/{appeal_id}/mark-submitted", response_model=AppealOut, status_code=201)
async def mark_submitted(
    appeal_id: uuid.UUID,
    body: MarkSubmittedRequest,
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """The user reports they pressed send on the site. 200 on an idempotent replay."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    appeal, created = await svc.mark_submitted(
        session,
        appeal,
        idempotency_key=body.idempotency_key,
        confirmation_number=body.confirmation_number,
        confirm=body.confirm,
    )
    if not created:
        response.status_code = 200
    return await _out(session, appeal)


@router.post("/{appeal_id}/cancel", response_model=AppealOut)
async def cancel(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    """Cancel the appeal."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await _out(session, await svc.cancel(session, appeal))


@router.get("/{appeal_id}/document")
async def get_document(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Download the stored ticket file; 410 when it was deleted or purged."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    content_type, data = await svc.read_document(session, appeal)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "no-store", "Content-Disposition": "inline"},
    )


@router.delete("/{appeal_id}/document", status_code=204)
async def delete_document(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Delete the stored ticket file (204)."""
    appeal = await svc.get_owned(session, user.id, appeal_id)
    await svc.delete_document(session, appeal)
    return Response(status_code=204)
