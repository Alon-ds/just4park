import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Response, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from services.appeals_service.services import appeals as svc
from services.appeals_service.services import drafting, storage
from services.appeals_service.services.autofill import PROFILES
from services.appeals_service.services.legal_sources import LEGAL_SOURCES
from services.appeals_service.services.procedure import PROCEDURE_RULES
from services.appeals_service.services.rules import AUTHORITIES, GROUNDS
from services.shared.auth import get_current_user
from services.shared.database import get_session
from services.shared.models import Appeal, User
from services.shared.schemas.appeal import (
    AnswersUpdate,
    AppealOut,
    AppealsMeta,
    AppealSummary,
    ApproveRequest,
    AutofillRequest,
    ClassificationOut,
    DeadlineOut,
    DocumentOut,
    DraftEdit,
    DraftOut,
    FieldOut,
    FieldsUpdate,
    MarkSubmittedRequest,
    Option,
    ProcedureOut,
    QuestionOut,
    ReviewOut,
    RuleOut,
)

router = APIRouter(prefix="/v1/appeals", tags=["appeals"])


def _procedure_out(appeal: Appeal) -> "ProcedureOut | None":
    if not appeal.procedure_rule_id or not appeal.procedure_version:
        return None
    rule = PROCEDURE_RULES.get(appeal.procedure_rule_id)
    if rule is None:
        return None
    source = LEGAL_SOURCES.get(rule.legal_source_id)
    alt_rules = [
        r
        for r in PROCEDURE_RULES.values()
        if r.authority == rule.authority
        and r.fine_type == rule.fine_type
        and r.rule_id != rule.rule_id
    ]
    return ProcedureOut(
        rule_id=rule.rule_id,
        version=appeal.procedure_version,
        procedure_type=rule.procedure_type.value,
        description=rule.description,
        deadline_days=rule.deadline_days,
        deadline_basis=rule.deadline_basis,
        selection_status="selected",
        source_url=source.url if source else "",
        alternatives=[a.rule_id for a in alt_rules],
    )


def _rule(r: object) -> RuleOut:
    return RuleOut(id=r.id, title=r.title, text=r.text, source=r.source)  # type: ignore[attr-defined]


async def _out(session: AsyncSession, appeal: Appeal) -> AppealOut:
    rv = svc.review_for(appeal)
    draft = await svc.current_draft(session, appeal.id)
    doc = await svc.get_document(session, appeal.id)
    return AppealOut(
        id=appeal.id,
        status=appeal.status.value,
        fields={k: FieldOut(**v) for k, v in (appeal.fields or {}).items()},
        ground=appeal.ground,
        facts=appeal.user_facts,
        evidence=(appeal.answers or {}).get("evidence"),
        review=ReviewOut(
            deadline=DeadlineOut(
                deadline=rv.deadline.deadline,
                days_left=rv.deadline.days_left,
                status=rv.deadline.status,  # type: ignore[arg-type]
                basis=rv.deadline.basis,
                source=rv.deadline.source,
            )
            if rv.deadline
            else None,
            route=_rule(rv.route) if rv.route else None,
            rules=[_rule(r) for r in rv.rules],
            questions=[QuestionOut(**q.__dict__) for q in rv.questions],
            warnings=rv.warnings,
            can_draft=rv.can_draft,
            classification=(
                ClassificationOut(
                    fine_type=appeal.fine_type,
                    status=appeal.classification_status,
                    method=appeal.classification_method,
                    evidence=appeal.classification_evidence or [],
                    conflicts=appeal.classification_conflicts or [],
                    requires_confirmation=appeal.classification_status != "classified",
                )
                if appeal.fine_type
                and appeal.classification_status
                and appeal.classification_method
                else None
            ),
            authority_key=appeal.authority_key,
            authority_resolution_status=appeal.authority_resolution_status,
            procedure=_procedure_out(appeal),
            legal_source_version=appeal.legal_source_version,
            processing_status=appeal.processing_status,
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
        extraction_ok=appeal.extraction_ok,
        autofill_target=appeal.autofill_target,
        autofill_sites=["demo"] + (["authority"] if appeal.authority in PROFILES else []),
        submission_reference=appeal.submission_reference,
        submitted_at=appeal.submitted_at,
        created_at=appeal.created_at,
    )


@router.get("/meta", response_model=AppealsMeta)
async def meta() -> AppealsMeta:
    return AppealsMeta(
        grounds=[Option(key=g.key, label=g.label) for g in GROUNDS.values()],
        authorities=[Option(key=a.key, label=a.name) for a in AUTHORITIES.values()],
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
    data = await file.read(storage.MAX_BYTES + 1)
    appeal = await svc.create_from_upload(session, user.id, file.content_type or "", data)
    await session.refresh(appeal)
    return await _out(session, appeal)


@router.get("", response_model=list[AppealSummary])
async def list_mine(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> list[AppealSummary]:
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
    return await _out(session, await svc.get_owned(session, user.id, appeal_id))


@router.put("/{appeal_id}/fields", response_model=AppealOut)
async def put_fields(
    appeal_id: uuid.UUID,
    body: FieldsUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await _out(session, await svc.update_fields(session, appeal, body))


@router.post("/{appeal_id}/extract", response_model=AppealOut)
async def retry_extraction(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await _out(session, await svc.retry_extraction(session, appeal))


@router.put("/{appeal_id}/answers", response_model=AppealOut)
async def put_answers(
    appeal_id: uuid.UUID,
    body: AnswersUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await _out(session, await svc.update_answers(session, appeal, body))


@router.post("/{appeal_id}/drafts", response_model=AppealOut, status_code=201)
async def create_draft(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    appeal = await svc.get_owned(session, user.id, appeal_id)
    await svc.generate_draft(session, appeal)
    return await _out(session, appeal)


@router.put("/{appeal_id}/drafts/current", response_model=AppealOut)
async def edit_draft(
    appeal_id: uuid.UUID,
    body: DraftEdit,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
    appeal = await svc.get_owned(session, user.id, appeal_id)
    await svc.edit_draft(session, appeal, body.body)
    return await _out(session, appeal)


@router.post("/{appeal_id}/approve", response_model=AppealOut)
async def approve(
    appeal_id: uuid.UUID,
    body: ApproveRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppealOut:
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
    """Package for ``scripts/appeal_autofill.py``, run on the user's own computer. Nothing is sent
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
    appeal = await svc.get_owned(session, user.id, appeal_id)
    return await _out(session, await svc.cancel(session, appeal))


@router.get("/{appeal_id}/document")
async def get_document(
    appeal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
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
    appeal = await svc.get_owned(session, user.id, appeal_id)
    await svc.delete_document(session, appeal)
    return Response(status_code=204)
