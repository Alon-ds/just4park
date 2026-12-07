"""Appeal lifecycle: upload → extract → confirm fields → answer questions → draft → approve →
autofill in the user's browser → the user presses "send" and reports the confirmation number.
Every state change after extraction is an explicit user action (FR-17)."""

import uuid
from copy import deepcopy
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.appeals_service.services import (
    autofill,
    clock,
    drafting,
    extraction,
    storage,
)
from services.appeals_service.services.classification import classify_fine
from services.appeals_service.services.procedure import (
    PROCEDURE_VERSION,
    select_procedure,
)
from services.appeals_service.services.rules import GROUNDS, normalize_authority
from services.shared.errors import CONFLICT, FORBIDDEN, NOT_FOUND, VALIDATION, AppError
from services.shared.models import (
    APPEAL_ACTIVE_UNIQUE,
    Appeal,
    AppealDocument,
    AppealDraft,
    AppealStatus,
)
from services.shared.schemas.appeal import AnswersUpdate, FieldsUpdate

DUPLICATE_APPEAL = "DUPLICATE_APPEAL"
CLARIFICATION_NEEDED = "CLARIFICATION_NEEDED"
INVALID_STATE = "INVALID_STATE"
DRAFT_CHANGED = "DRAFT_CHANGED"
PLACEHOLDERS_REMAIN = "PLACEHOLDERS_REMAIN"
CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
FILE_GONE = "FILE_GONE"
NO_SITE_PROFILE = "NO_SITE_PROFILE"

_EDITABLE = {
    AppealStatus.UPLOADED,
    AppealStatus.EXTRACTED,
    AppealStatus.CONFIRMED,
    AppealStatus.DRAFTED,
    AppealStatus.APPROVED,
    AppealStatus.PENDING_USER_SUBMIT,  # the user may still fix things before pressing "send"
}


def _duplicate(existing_id: uuid.UUID | None) -> AppError:
    details = {"existing_appeal_id": str(existing_id)} if existing_id else None
    return AppError(
        DUPLICATE_APPEAL, "An active appeal already exists for this ticket", 409, details
    )


async def get_owned(session: AsyncSession, user_id: uuid.UUID, appeal_id: uuid.UUID) -> Appeal:
    appeal = await session.get(Appeal, appeal_id)
    if appeal is None:
        raise AppError(NOT_FOUND, "Appeal not found", 404)
    if appeal.user_id != user_id:
        raise AppError(FORBIDDEN, "Not your appeal", 403)
    return appeal


async def get_document(session: AsyncSession, appeal_id: uuid.UUID) -> AppealDocument | None:
    rows = await session.execute(
        select(AppealDocument)
        .where(AppealDocument.appeal_id == appeal_id)
        .order_by(AppealDocument.uploaded_at.desc())
        .limit(1)
    )
    return rows.scalar_one_or_none()


async def current_draft(session: AsyncSession, appeal_id: uuid.UUID) -> AppealDraft | None:
    rows = await session.execute(
        select(AppealDraft)
        .where(AppealDraft.appeal_id == appeal_id)
        .where(AppealDraft.is_obsolete.is_(False))
        .order_by(AppealDraft.version.desc())
        .limit(1)
    )
    return rows.scalar_one_or_none()


def _require_editable(appeal: Appeal) -> None:
    if appeal.status not in _EDITABLE:
        raise AppError(INVALID_STATE, f"Appeal is {appeal.status.value}", 409)


async def create_from_upload(
    session: AsyncSession, user_id: uuid.UUID, content_type: str, data: bytes
) -> Appeal:
    storage.validate_upload(content_type, data)
    doc = storage.new_document(None, content_type, data)
    # The same file uploaded again while an appeal for it is active is a duplicate.
    existing = await session.execute(
        select(Appeal.id)
        .join(AppealDocument, AppealDocument.appeal_id == Appeal.id)
        .where(
            Appeal.user_id == user_id,
            Appeal.status != AppealStatus.CANCELLED,
            AppealDocument.sha256 == doc.sha256,
        )
        .limit(1)
    )
    existing_id = existing.scalar_one_or_none()
    if existing_id is not None:
        raise _duplicate(existing_id)

    fields, ok = await extraction.extract_fields(content_type, data)
    appeal = Appeal(
        user_id=user_id,
        status=AppealStatus.EXTRACTED if ok else AppealStatus.UPLOADED,
        fields=fields,
        extraction_ok=ok,
        original_fields=deepcopy(fields) if ok else None,
        processing_status="extraction_failed" if not ok else "classification_pending",
    )
    if ok:
        _classify_and_resolve(appeal, fields)
    session.add(appeal)
    await session.flush()
    doc.appeal_id = appeal.id
    session.add(doc)
    await session.commit()
    return appeal


async def update_fields(session: AsyncSession, appeal: Appeal, body: FieldsUpdate) -> Appeal:
    _require_editable(appeal)
    authority = normalize_authority(body.authority) or body.authority.strip()
    values: dict[str, Any] = {
        "ticket_number": body.ticket_number,
        "authority": authority,
        "violation_date": body.violation_date.isoformat(),
        "violation_time": (body.violation_time or "").strip() or None,
        "violation_reason": body.violation_reason.strip(),
        "violation_code": (body.violation_code or "").strip() or None,
        "vehicle_plate": (body.vehicle_plate or "").strip() or None,
        "location": (body.location or "").strip() or None,
        "amount": (body.amount or "").strip() or None,
        "inspector_note": (body.inspector_note or "").strip() or None,
        "payment_deadline": (body.payment_deadline.isoformat() if body.payment_deadline else None),
        "receipt_date": body.receipt_date.isoformat() if body.receipt_date else None,
    }
    if body.violation_date > clock.utcnow().date():
        raise AppError(VALIDATION, "violation_date is in the future", 422)

    dup = await session.execute(
        select(Appeal.id).where(
            Appeal.user_id == appeal.user_id,
            Appeal.id != appeal.id,
            Appeal.status != AppealStatus.CANCELLED,
            Appeal.authority == authority,
            Appeal.ticket_number == body.ticket_number,
        )
    )
    dup_id = dup.scalar_one_or_none()
    if dup_id is not None:
        raise _duplicate(dup_id)

    old = appeal.fields or {}
    new_fields: dict[str, Any] = {}
    for name, value in values.items():
        prev = old.get(name) or {}
        changed = prev.get("value") != value
        new_fields[name] = {
            "value": value,
            "confidence": 1.0 if changed else prev.get("confidence", 1.0),
            "uncertain": False,
            "problem": None,
            "source": "user" if changed or prev.get("source") == "user" else "extracted",
        }
    appeal.fields = new_fields
    appeal.ticket_number = body.ticket_number
    appeal.authority = authority
    appeal.violation_date = body.violation_date
    appeal.violation_reason = values["violation_reason"]
    _classify_and_resolve(appeal, new_fields)
    appeal.user_confirmed_at = clock.utcnow()
    corrections = dict(appeal.user_corrections or {})
    for name, value in values.items():
        previous = (old.get(name) or {}).get("value")
        if previous != value:
            corrections[name] = {
                "original_value": previous,
                "corrected_value": value,
                "corrected_at": clock.utcnow().isoformat(),
            }
    appeal.user_corrections = corrections
    appeal.procedure_rule_id = None
    appeal.procedure_version = None
    await _invalidate_drafts(session, appeal.id)
    # Any approval was for a letter built from the old facts.
    appeal.status = AppealStatus.CONFIRMED
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if APPEAL_ACTIVE_UNIQUE in str(exc.orig):
            raise _duplicate(None) from exc
        raise
    await session.refresh(appeal)
    return appeal


async def retry_extraction(session: AsyncSession, appeal: Appeal) -> Appeal:
    if appeal.status not in (AppealStatus.UPLOADED, AppealStatus.EXTRACTED):
        raise AppError(
            INVALID_STATE, "Extraction can only be retried before field confirmation", 409
        )
    content_type, data = await read_document(session, appeal)
    fields, ok = await extraction.extract_fields(content_type, data)
    appeal.fields = fields
    appeal.extraction_ok = ok
    appeal.status = AppealStatus.EXTRACTED if ok else AppealStatus.UPLOADED
    appeal.original_fields = deepcopy(fields) if ok else None
    appeal.processing_status = "extraction_failed" if not ok else "classification_pending"
    appeal.user_corrections = appeal.user_corrections or {}
    appeal.procedure_rule_id = None
    appeal.procedure_version = None
    if ok:
        _classify_and_resolve(appeal, fields)
    else:
        _clear_classification(appeal)
    await _invalidate_drafts(session, appeal.id)
    await session.commit()
    await session.refresh(appeal)
    return appeal


async def update_answers(session: AsyncSession, appeal: Appeal, body: AnswersUpdate) -> Appeal:
    _require_editable(appeal)
    if body.ground not in GROUNDS:
        raise AppError(VALIDATION, "Unknown ground", 422, {"allowed": sorted(GROUNDS)})
    appeal.ground = body.ground
    appeal.user_facts = body.facts.strip() or None
    appeal.answers = {"evidence": body.evidence.strip()}
    appeal.procedure_rule_id = None
    appeal.procedure_version = None
    await _invalidate_drafts(session, appeal.id)
    if appeal.status in (AppealStatus.DRAFTED, AppealStatus.APPROVED):
        appeal.status = AppealStatus.CONFIRMED
    await session.commit()
    return appeal


def review_for(appeal: Appeal) -> drafting.Review:
    return drafting.review(
        appeal.fields or {},
        appeal.ground,
        appeal.user_facts,
        appeal.answers or {},
        clock.utcnow().date(),
    )


def _clear_classification(appeal: Appeal) -> None:
    appeal.fine_type = None
    appeal.classification_status = None
    appeal.classification_method = None
    appeal.classification_evidence = None
    appeal.classification_conflicts = None
    appeal.authority_key = None
    appeal.authority_resolution_status = None
    appeal.classified_at = None
    appeal.knowledge_base_version = None


def _classify_and_resolve(appeal: Appeal, fields: dict[str, Any]) -> None:
    result = classify_fine(fields)
    appeal.fine_type = result.fine_type
    appeal.classification_status = result.status.value
    appeal.classification_method = result.method
    appeal.classification_evidence = result.evidence
    appeal.classification_conflicts = result.conflicts
    authority_value = (fields.get("authority") or {}).get("value")
    appeal.authority_key = normalize_authority(str(authority_value) if authority_value else None)
    appeal.authority_resolution_status = "resolved" if appeal.authority_key else "unresolved"
    appeal.classified_at = clock.utcnow()
    appeal.knowledge_base_version = "2026-12-07"
    appeal.legal_source_version = "2026-12-07"
    appeal.processing_status = (
        "needs_confirmation" if result.requires_confirmation else "classified"
    )
    _select_procedure(appeal, result, fields)


def _select_procedure(
    appeal: Appeal, classification: "Classification", fields: dict[str, Any]
) -> None:
    from services.appeals_service.services.classification import Classification

    receipt_raw = (fields.get("receipt_date") or {}).get("value")
    receipt_date: date | None = None
    if receipt_raw:
        try:
            receipt_date = date.fromisoformat(str(receipt_raw))
        except (ValueError, TypeError):
            pass
    sel = select_procedure(classification, appeal.authority_key, receipt_date, clock.utcnow().date())
    if sel.procedure:
        appeal.procedure_rule_id = sel.procedure.rule_id
        appeal.procedure_version = PROCEDURE_VERSION
    else:
        appeal.procedure_rule_id = None
        appeal.procedure_version = None


async def _invalidate_drafts(session: AsyncSession, appeal_id: uuid.UUID) -> None:
    await session.execute(
        update(AppealDraft).where(AppealDraft.appeal_id == appeal_id).values(is_obsolete=True)
    )


async def _next_version(session: AsyncSession, appeal_id: uuid.UUID) -> int:
    top = await session.execute(
        select(func.max(AppealDraft.version)).where(AppealDraft.appeal_id == appeal_id)
    )
    return int(top.scalar() or 0) + 1


async def generate_draft(session: AsyncSession, appeal: Appeal) -> AppealDraft:
    _require_editable(appeal)
    if appeal.status in (AppealStatus.UPLOADED, AppealStatus.EXTRACTED):
        raise AppError(INVALID_STATE, "Confirm the ticket fields before drafting", 409)
    rv = review_for(appeal)
    if not rv.can_draft:
        raise AppError(
            CLARIFICATION_NEEDED,
            "Answer the open questions before drafting",
            409,
            {"questions": [q.__dict__ for q in rv.questions if q.blocking]},
        )
    assert appeal.ground is not None and appeal.user_facts is not None
    body, citations = drafting.build_draft(
        appeal.fields, appeal.ground, appeal.user_facts, appeal.answers or {}, clock.utcnow().date()
    )
    draft = AppealDraft(
        appeal_id=appeal.id,
        version=await _next_version(session, appeal.id),
        body=body,
        text_hash=drafting.text_hash(body),
        citations=citations,
        edited_by_user=False,
    )
    session.add(draft)
    appeal.status = AppealStatus.DRAFTED
    await session.commit()
    return draft


async def edit_draft(session: AsyncSession, appeal: Appeal, body: str) -> AppealDraft:
    _require_editable(appeal)
    prev = await current_draft(session, appeal.id)
    if prev is None:
        raise AppError(INVALID_STATE, "No draft to edit", 409)
    draft = AppealDraft(
        appeal_id=appeal.id,
        version=prev.version + 1,
        body=body,
        text_hash=drafting.text_hash(body),
        citations=prev.citations,
        edited_by_user=True,
    )
    session.add(draft)
    appeal.status = AppealStatus.DRAFTED  # an edit always needs a fresh approval
    await session.commit()
    return draft


async def approve(
    session: AsyncSession, appeal: Appeal, draft_id: uuid.UUID, text_hash: str
) -> AppealDraft:
    _require_editable(appeal)
    draft = await current_draft(session, appeal.id)
    if draft is None or draft.id != draft_id or draft.text_hash != text_hash:
        raise AppError(DRAFT_CHANGED, "The draft changed; review the latest version", 409)
    missing = drafting.unfilled_placeholders(draft.body)
    if missing:
        raise AppError(PLACEHOLDERS_REMAIN, "Fill in the placeholders", 422, {"missing": missing})
    if appeal.status not in (
        AppealStatus.DRAFTED,
        AppealStatus.APPROVED,
        AppealStatus.PENDING_USER_SUBMIT,
    ):
        raise AppError(INVALID_STATE, f"Appeal is {appeal.status.value}", 409)
    draft.approved_at = clock.utcnow()
    appeal.status = AppealStatus.APPROVED
    await session.commit()
    return draft


async def prepare_autofill(
    session: AsyncSession,
    appeal: Appeal,
    *,
    text_hash: str,
    target: str,
    confirm: bool,
    full_name: str | None,
    id_number: str | None,
) -> dict[str, Any]:
    """Approved text → package for the user's browser. Status becomes ``pending_user_submit``: the
    user still has to press "send" on the site themselves."""
    if appeal.status == AppealStatus.SUBMITTED_BY_USER:
        raise AppError(INVALID_STATE, "The user already reported this appeal as submitted", 409)
    if not confirm:
        raise AppError(CONFIRMATION_REQUIRED, "Explicit confirmation is required", 422)
    if appeal.status not in (AppealStatus.APPROVED, AppealStatus.PENDING_USER_SUBMIT):
        raise AppError(INVALID_STATE, "Approve the draft first", 409)
    draft = await current_draft(session, appeal.id)
    if draft is None or draft.approved_at is None or draft.text_hash != text_hash:
        raise AppError(DRAFT_CHANGED, "The approved text does not match", 409)
    if target == autofill.AUTHORITY and (appeal.authority or "") not in autofill.PROFILES:
        raise AppError(
            NO_SITE_PROFILE, "No site profile for this authority; use the demo form", 422
        )
    package = autofill.build_package(
        appeal_id=str(appeal.id),
        target=target,
        authority=appeal.authority,
        fields=appeal.fields or {},
        letter=draft.body,
        text_hash=draft.text_hash,
        full_name=full_name,
        id_number=id_number,
    )
    appeal.status = AppealStatus.PENDING_USER_SUBMIT
    appeal.autofill_target = target
    appeal.autofill_prepared_at = clock.utcnow()
    await session.commit()
    return package


async def mark_submitted(
    session: AsyncSession,
    appeal: Appeal,
    *,
    idempotency_key: str,
    confirmation_number: str,
    confirm: bool,
) -> tuple[Appeal, bool]:
    """The user reports they pressed "send". Requires the authority's confirmation number as
    evidence. (appeal, created); replaying the same key returns the earlier result."""
    if appeal.status == AppealStatus.SUBMITTED_BY_USER:
        if appeal.submit_idempotency_key == idempotency_key:
            return appeal, False
        raise AppError(INVALID_STATE, "Already reported as submitted", 409)
    if not confirm:
        raise AppError(CONFIRMATION_REQUIRED, "Explicit confirmation is required", 422)
    if appeal.status != AppealStatus.PENDING_USER_SUBMIT:
        raise AppError(INVALID_STATE, "Open the filled form before reporting a submission", 409)
    draft = await current_draft(session, appeal.id)
    if draft is None or draft.approved_at is None:
        raise AppError(DRAFT_CHANGED, "No approved draft", 409)
    appeal.status = AppealStatus.SUBMITTED_BY_USER
    appeal.submit_idempotency_key = idempotency_key
    appeal.submission_reference = confirmation_number.strip()
    appeal.submitted_text_hash = draft.text_hash
    appeal.submitted_at = clock.utcnow()
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(CONFLICT, "Idempotency key already used", 409) from exc
    return appeal, True


async def cancel(session: AsyncSession, appeal: Appeal) -> Appeal:
    if appeal.status == AppealStatus.SUBMITTED_BY_USER:
        raise AppError(INVALID_STATE, "A submitted appeal cannot be cancelled", 409)
    appeal.status = AppealStatus.CANCELLED
    doc = await get_document(session, appeal.id)
    if doc is not None and doc.ciphertext is not None:
        storage.wipe(doc)
    await session.commit()
    return appeal


async def delete_document(session: AsyncSession, appeal: Appeal) -> None:
    doc = await get_document(session, appeal.id)
    if doc is not None and doc.ciphertext is not None:
        storage.wipe(doc)
        await session.commit()


async def read_document(session: AsyncSession, appeal: Appeal) -> tuple[str, bytes]:
    doc = await get_document(session, appeal.id)
    if doc is None or doc.ciphertext is None or doc.purge_after <= clock.utcnow():
        raise AppError(FILE_GONE, "The file was deleted", 410)
    return doc.content_type, storage.decrypt(doc.ciphertext)


async def list_mine(session: AsyncSession, user_id: uuid.UUID) -> list[Appeal]:
    rows = await session.execute(
        select(Appeal).where(Appeal.user_id == user_id).order_by(Appeal.created_at.desc())
    )
    return list(rows.scalars())
