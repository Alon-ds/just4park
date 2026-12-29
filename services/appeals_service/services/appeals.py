"""Appeal lifecycle: upload → extract → confirm fields → answer questions → draft → approve →
autofill in the user's browser → the user presses "send" and reports the confirmation number.
Every state change after extraction is an explicit user action (FR-17)."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.appeals_service.services import autofill, clock, drafting, extraction, storage
from services.appeals_service.services.rules import (
    GROUNDS,
    location_identifies_tel_aviv,
    normalize_authority,
)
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
    """The 409 error for a ticket that already has an active appeal, with the id of the existing
    appeal when known.
    """
    details = {"existing_appeal_id": str(existing_id)} if existing_id else None
    return AppError(
        DUPLICATE_APPEAL, "An active appeal already exists for this ticket", 409, details
    )


async def get_owned(session: AsyncSession, user_id: uuid.UUID, appeal_id: uuid.UUID) -> Appeal:
    """The appeal if it belongs to the user: 404 when it does not exist and 403 when it is another
    user's.
    """
    appeal = await session.get(Appeal, appeal_id)
    if appeal is None:
        raise AppError(NOT_FOUND, "Appeal not found", 404)
    if appeal.user_id != user_id:
        raise AppError(FORBIDDEN, "Not your appeal", 403)
    return appeal


async def get_document(session: AsyncSession, appeal_id: uuid.UUID) -> AppealDocument | None:
    """The latest stored ticket file of an appeal, or None."""
    rows = await session.execute(
        select(AppealDocument)
        .where(AppealDocument.appeal_id == appeal_id)
        .order_by(AppealDocument.uploaded_at.desc())
        .limit(1)
    )
    return rows.scalar_one_or_none()


async def current_draft(session: AsyncSession, appeal_id: uuid.UUID) -> AppealDraft | None:
    """The latest draft version of an appeal, or None."""
    rows = await session.execute(
        select(AppealDraft)
        .where(AppealDraft.appeal_id == appeal_id)
        .order_by(AppealDraft.version.desc())
        .limit(1)
    )
    return rows.scalar_one_or_none()


def draft_matches_facts(appeal: Appeal, draft: AppealDraft | None) -> bool:
    """Return True only if the saved draft was written for the facts as they are now.

    When a draft is made, a fingerprint (hash) of its input is saved with it. This function builds
    the input again from the appeal's current fields, grounds, facts and answers and compares the
    fingerprints. If anything changed, or the appeal is missing grounds or facts, the draft is out
    of date and the answer is False.
    """
    if draft is None or not appeal.ground or not appeal.user_facts:
        return False
    metadata = draft.generation_metadata or {}
    recorded_hash = metadata.get("input_hash")
    if not isinstance(recorded_hash, str) or not recorded_hash:
        return False
    current_input = drafting.build_drafting_input(
        appeal.fields or {},
        appeal.ground,
        appeal.user_facts,
        appeal.answers or {},
        clock.utcnow().date(),
    )
    return recorded_hash == drafting.drafting_input_hash(current_input)


def _require_editable(appeal: Appeal) -> None:
    """Raise a 409 error unless the appeal is in a status that still allows changes."""
    if appeal.status not in _EDITABLE:
        raise AppError(INVALID_STATE, f"Appeal is {appeal.status.value}", 409)


def apply_location_authority_rule(appeal: Appeal) -> bool:
    """If the ticket has no authority yet but its location clearly names Tel Aviv, fill in the
    authority "tel_aviv". Returns True if it changed something.

    A value typed by the user is never replaced. The filled value is marked as inferred from the
    location and uncertain, so the user can check it.
    """
    fields = appeal.fields or {}
    authority = fields.get("authority")
    location = fields.get("location")
    if (
        not isinstance(authority, dict)
        or authority.get("value") is not None
        or authority.get("source") == "user"
    ):
        return False
    location_value = location.get("value") if isinstance(location, dict) else None
    if not isinstance(location_value, str) or not location_identifies_tel_aviv(location_value):
        return False
    next_fields = dict(fields)
    next_fields["authority"] = {
        "value": "tel_aviv",
        "confidence": None,
        "uncertain": True,
        "problem": None,
        "source": "inferred_location",
    }
    appeal.fields = next_fields
    appeal.authority = "tel_aviv"
    return True


def authority_route_supported(appeal: Appeal) -> bool:
    """Return True only if this ticket may use the automatic municipal-portal route.

    It runs the ticket classifier and allows the route only when the ticket is clearly a regular
    parking ticket from Tel Aviv. Anything unclear or of another kind is not supported.
    """
    from services.appeals_service.services.classification import TicketKind, classify_ticket

    fields = appeal.fields or {}

    def field_value(name: str) -> str | None:
        """The text value of a ticket field, or None when it is not text."""
        value = (fields.get(name) or {}).get("value")
        return value if isinstance(value, str) else None

    classification = classify_ticket(
        authority=appeal.authority,
        violation_reason=field_value("violation_reason"),
        offense_code=field_value("violation_code"),
        inspector_note=field_value("inspector_note"),
        location=field_value("location"),
    )
    return classification.supported and classification.kind == TicketKind.PARKING


async def create_from_upload(
    session: AsyncSession, user_id: uuid.UUID, content_type: str, data: bytes
) -> Appeal:
    """Create an appeal from an uploaded ticket: validate and encrypt the file, refuse a duplicate
    of an active appeal, store the appeal, and read the ticket fields with the extractor.
    """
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
    )
    session.add(appeal)
    await session.flush()
    doc.appeal_id = appeal.id
    session.add(doc)
    await session.commit()
    return appeal


async def update_fields(session: AsyncSession, appeal: Appeal, body: FieldsUpdate) -> Appeal:
    """Save the user's corrections of the ticket fields. The authority is normalized, the saved
    values count as confirmed by the user, and the appeal moves to the confirmed status.
    """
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
    }
    for name in extraction.APPLICANT_FIELDS:
        if name in body.model_fields_set:
            values[name] = getattr(body, name)
    if body.violation_date > clock.utcnow().date():
        raise AppError(
            VALIDATION, "violation_date is in the future", 422, {"field": "violation_date"}
        )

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
    changed_facts = any(
        (old.get(name) or {}).get("value") != value for name, value in values.items()
    )
    new_fields: dict[str, Any] = {}
    for name, value in values.items():
        prev = old.get(name) or {}
        changed = prev.get("value") != value
        inferred_location = (
            name == "authority" and prev.get("source") == "inferred_location" and not changed
        )
        new_fields[name] = {
            "value": value,
            "confidence": None
            if inferred_location
            else (1.0 if changed else prev.get("confidence", 1.0)),
            "uncertain": False,
            "problem": None,
            "source": (
                "inferred_location"
                if inferred_location
                else "user"
                if changed or prev.get("source") == "user"
                else "extracted"
            ),
        }
    for name in extraction.APPLICANT_FIELDS:
        if name not in new_fields and name in old:
            new_fields[name] = old[name]
    appeal.fields = new_fields
    appeal.ticket_number = body.ticket_number
    appeal.authority = authority
    appeal.violation_date = body.violation_date
    appeal.violation_reason = values["violation_reason"]
    # An unchanged reconfirmation must preserve an approved draft.
    if changed_facts or appeal.status in (AppealStatus.UPLOADED, AppealStatus.EXTRACTED):
        if changed_facts:
            draft = await current_draft(session, appeal.id)
            if draft:
                draft.approved_at = None
        appeal.status = AppealStatus.CONFIRMED
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if APPEAL_ACTIVE_UNIQUE in str(exc.orig):
            race = await session.execute(
                select(Appeal.id)
                .where(
                    Appeal.user_id == appeal.user_id,
                    Appeal.id != appeal.id,
                    Appeal.status != AppealStatus.CANCELLED,
                    Appeal.authority == authority,
                    Appeal.ticket_number == body.ticket_number,
                )
                .limit(1)
            )
            raise _duplicate(race.scalar_one_or_none()) from exc
        raise
    await session.refresh(appeal)
    return appeal


async def retry_extraction(session: AsyncSession, appeal: Appeal) -> Appeal:
    """Read the ticket fields again from the stored file. Allowed only before the fields were
    confirmed.
    """
    if appeal.status not in (AppealStatus.UPLOADED, AppealStatus.EXTRACTED):
        raise AppError(
            INVALID_STATE, "Extraction can only be retried before field confirmation", 409
        )
    content_type, data = await read_document(session, appeal)
    extracted, ok = await extraction.extract_fields(content_type, data)
    current = await session.scalar(
        select(Appeal)
        .where(Appeal.id == appeal.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if current is None:
        raise AppError(NOT_FOUND, "Appeal not found", 404)
    if current.status not in (AppealStatus.UPLOADED, AppealStatus.EXTRACTED):
        raise AppError(
            INVALID_STATE, "Extraction can only be retried before field confirmation", 409
        )

    previous = current.fields or {}
    merged: extraction.FieldMap = {}
    for name in (*extraction.FIELDS, *extraction.APPLICANT_FIELDS):
        old = previous.get(name)
        new = extracted[name]
        if isinstance(old, dict) and (
            (not ok and current.extraction_ok)
            or old.get("source") == "user"
            or (new["value"] is None and old.get("value") is not None)
        ):
            merged[name] = old
        else:
            merged[name] = new
    current.fields = merged
    apply_location_authority_rule(current)
    has_usable_fields = any(field.get("value") is not None for field in merged.values())
    current.extraction_ok = ok or (current.extraction_ok and has_usable_fields)
    current.status = AppealStatus.EXTRACTED if current.extraction_ok else AppealStatus.UPLOADED
    await session.commit()
    await session.refresh(current)
    return current


async def update_answers(session: AsyncSession, appeal: Appeal, body: AnswersUpdate) -> Appeal:
    """Save the grounds, the facts, the evidence description and the questionnaire answers. The
    ground and every answer are validated against the ticket type, and when the facts change an
    existing draft stops matching and a new one is needed.
    """
    _require_editable(appeal)
    from services.appeals_service.services.classification import TicketKind, classify_ticket

    fields = appeal.fields or {}
    classification = classify_ticket(
        authority=appeal.authority,
        violation_reason=(fields.get("violation_reason") or {}).get("value"),
        offense_code=(fields.get("violation_code") or {}).get("value"),
        inspector_note=(fields.get("inspector_note") or {}).get("value"),
    )
    is_municipal_riding = classification.kind in {
        TicketKind.SCOOTER,
        TicketKind.E_BIKE,
        TicketKind.MUNICIPAL,
    }
    selected = list(dict.fromkeys(body.grounds or ([body.ground] if body.ground else [])))
    if not selected and body.facts.strip():
        selected = ["other"]
    if not selected or set(selected) - set(GROUNDS):
        raise AppError(VALIDATION, "Unknown ground", 422, {"allowed": sorted(GROUNDS)})
    if is_municipal_riding and set(selected) & drafting.PARKING_ONLY_GROUNDS:
        raise AppError(
            VALIDATION,
            "Parking ground is not applicable to this ticket",
            422,
            {"field": "grounds"},
        )
    allowed = {item.key: item for group in drafting.QUESTIONNAIRES.values() for item in group}
    if set(body.responses) - set(allowed):
        raise AppError(VALIDATION, "Unknown questionnaire field", 422)
    for key, answer in body.responses.items():
        item = allowed[key]
        if len(answer) > 2000 or (
            item.input_type == "choice" and answer and answer not in item.options
        ):
            raise AppError(VALIDATION, "Invalid questionnaire answer", 422, {"field": key})
    previous_answers = appeal.answers or {}
    active_responses = (
        {}
        if is_municipal_riding
        else {
            key: value
            for key, value in body.responses.items()
            if key
            in {item.key for ground in selected for item in drafting.QUESTIONNAIRES.get(ground, ())}
        }
    )
    active_evidence = "" if is_municipal_riding else body.evidence.strip()
    legacy_answers = previous_answers.get("legacy_answers")
    if (
        is_municipal_riding
        and legacy_answers is None
        and (previous_answers.get("responses") or previous_answers.get("grounds"))
    ):
        legacy_answers = {
            "ground": appeal.ground,
            "grounds": previous_answers.get("grounds"),
            "responses": previous_answers.get("responses"),
            "evidence": previous_answers.get("evidence"),
        }
    changed_facts = (
        appeal.ground != selected[0]
        or previous_answers.get("grounds", [appeal.ground] if appeal.ground else []) != selected
        or (appeal.user_facts or "") != body.facts
        or str(previous_answers.get("evidence") or "") != active_evidence
        or (previous_answers.get("responses") or {}) != active_responses
    )
    appeal.ground = selected[0]
    appeal.user_facts = body.facts or None
    appeal.answers = {
        **(appeal.answers or {}),
        "grounds": selected,
        "evidence": active_evidence,
        "responses": active_responses,
    }
    if legacy_answers is not None:
        appeal.answers["legacy_answers"] = legacy_answers
    if changed_facts and appeal.status in (
        AppealStatus.DRAFTED,
        AppealStatus.APPROVED,
        AppealStatus.PENDING_USER_SUBMIT,
    ):
        draft = await current_draft(session, appeal.id)
        if draft:
            draft.approved_at = None
        appeal.status = AppealStatus.CONFIRMED
    await session.commit()
    return appeal


def review_for(appeal: Appeal) -> drafting.Review:
    """The pre-drafting review of the appeal: its deadline, rules, open questions, warnings and
    questionnaire.
    """
    return drafting.review(
        appeal.fields or {},
        appeal.ground,
        appeal.user_facts,
        appeal.answers or {},
        clock.utcnow().date(),
        (appeal.answers or {}).get("grounds"),
    )


async def _next_version(session: AsyncSession, appeal_id: uuid.UUID) -> int:
    """The next draft version number of the appeal."""
    top = await session.execute(
        select(func.max(AppealDraft.version)).where(AppealDraft.appeal_id == appeal_id)
    )
    return int(top.scalar() or 0) + 1


async def generate_draft(
    session: AsyncSession, appeal: Appeal, *, provider: str = "deterministic"
) -> AppealDraft:
    """Create a new draft under a lock on the appeal. It needs confirmed fields and no blocking
    question. The "deterministic" provider builds the text from templates. The "bedrock"
    provider asks the model, and the result is accepted only if every claim is supported by the
    facts or a legal source; if it fails, a deterministic draft is saved with the reason as a
    fallback.
    """
    locked = await session.execute(
        select(Appeal)
        .where(Appeal.id == appeal.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    appeal = locked.scalar_one()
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
    if provider not in {"deterministic", "bedrock"}:
        raise AppError(VALIDATION, "Unknown drafting provider", 422)
    drafting_input = drafting.build_drafting_input(
        appeal.fields, appeal.ground, appeal.user_facts, appeal.answers or {}, clock.utcnow().date()
    )
    input_hash = drafting.drafting_input_hash(drafting_input)
    previous = await current_draft(session, appeal.id)
    if (
        previous
        and (previous.generation_metadata or {}).get("input_hash") == input_hash
        and (previous.generation_metadata or {}).get("requested_provider") == provider
        and (
            provider != "bedrock"
            or (previous.generation_metadata or {}).get("prompt_version")
            == drafting.LEGAL_PROMPT_VERSION
        )
    ):
        if appeal.status == AppealStatus.CONFIRMED:
            appeal.status = AppealStatus.DRAFTED
            await session.commit()
        return previous
    metadata: dict[str, Any] = {
        "requested_provider": provider,
        "input_hash": input_hash,
        "prompt_version": drafting.LEGAL_PROMPT_VERSION if provider == "bedrock" else None,
        "source": "confirmed_user_facts",
        "legal_sources": "approved_only",
        "requires_user_confirmation": False,
    }
    if previous is not None:
        metadata["previous_body"] = previous.body
    if provider == "bedrock":
        from services.shared.config import settings

        if not settings.APPEALS_BEDROCK_DRAFTING_ENABLED:
            raise AppError(VALIDATION, "AI drafting is not enabled", 409)
        if settings.APPEALS_DRAFTING_PROVIDER != "bedrock":
            raise AppError(VALIDATION, "Bedrock drafting provider is not configured", 409)
        try:
            ai_result = await drafting.build_ai_draft(
                appeal.fields,
                appeal.ground,
                appeal.user_facts,
                appeal.answers or {},
                clock.utcnow().date(),
            )
            body, citations = ai_result.body, ai_result.citations
            metadata.update(
                {
                    "provider": "bedrock",
                    "generation_provider": "bedrock",
                    "model_id": ai_result.model_id,
                    "validation_status": "validated",
                    "selected_arguments": [
                        claim["text"] for claim in ai_result.claims if claim["kind"] == "argument"
                    ],
                    "claims": ai_result.claims,
                    "supporting_fact_ids": ai_result.supporting_fact_ids,
                    "legal_source_ids": ai_result.legal_source_ids,
                    "verified_legal_sources": ai_result.citations,
                    "missing_information": ai_result.missing_information,
                    "conflicts": ai_result.conflicts,
                    "contradictions": ai_result.conflicts,
                    "warnings": ai_result.warnings,
                    "requires_user_confirmation": ai_result.requires_user_confirmation,
                    "token_usage": {
                        "input_tokens": ai_result.input_tokens,
                        "output_tokens": ai_result.output_tokens,
                    },
                    "estimated_cost_usd": ai_result.estimated_cost_usd,
                    "latency_ms": ai_result.latency_ms,
                }
            )
        except Exception as exc:
            # Do not log ticket/user content or provider exception details.
            import logging

            logging.getLogger(__name__).warning(
                "Bedrock drafting failed; using deterministic draft reason=%s",
                exc.code if isinstance(exc, drafting.DraftingFailure) else "provider_failure",
            )
            body, citations = drafting.build_draft(
                appeal.fields,
                appeal.ground,
                appeal.user_facts,
                appeal.answers or {},
                clock.utcnow().date(),
            )
            metadata.update(
                {
                    "provider": "deterministic_fallback",
                    "generation_provider": "deterministic_fallback",
                    "validation_status": "fallback",
                    "fallback_reason": (
                        exc.code
                        if isinstance(exc, drafting.DraftingFailure)
                        else "provider_failure"
                    ),
                    "requires_user_confirmation": False,
                }
            )
    else:
        body, citations = drafting.build_draft(
            appeal.fields,
            appeal.ground,
            appeal.user_facts,
            appeal.answers or {},
            clock.utcnow().date(),
        )
        metadata["provider"] = "deterministic"
        metadata["generation_provider"] = "deterministic"
        metadata["validation_status"] = "deterministic"
    draft = AppealDraft(
        appeal_id=appeal.id,
        version=await _next_version(session, appeal.id),
        body=body,
        text_hash=drafting.text_hash(body),
        citations=citations,
        edited_by_user=False,
        generation_metadata=metadata,
    )
    session.add(draft)
    appeal.status = AppealStatus.DRAFTED
    await session.commit()
    return draft


async def edit_draft(session: AsyncSession, appeal: Appeal, body: str) -> AppealDraft:
    """Save the user's own edit as a new draft version. Refused (409) when there is no draft or the
    facts changed since it was made.
    """
    _require_editable(appeal)
    prev = await current_draft(session, appeal.id)
    if prev is None:
        raise AppError(INVALID_STATE, "No draft to edit", 409)
    if appeal.status == AppealStatus.CONFIRMED or not draft_matches_facts(appeal, prev):
        raise AppError(DRAFT_CHANGED, "Regenerate the draft after changing the facts", 409)
    draft = AppealDraft(
        appeal_id=appeal.id,
        version=prev.version + 1,
        body=body,
        text_hash=drafting.text_hash(body),
        citations=prev.citations,
        edited_by_user=True,
        generation_metadata={**(prev.generation_metadata or {}), "edited_by_user": True},
    )
    session.add(draft)
    appeal.status = AppealStatus.DRAFTED  # an edit always needs a fresh approval
    await session.commit()
    return draft


async def revise_draft(
    session: AsyncSession,
    appeal: Appeal,
    action: str,
    draft_id: uuid.UUID,
    text_hash: str,
) -> AppealDraft:
    """Create a reviewed AI revision from the confirmed case, never from stale text alone."""
    from services.shared.config import settings

    if (
        not settings.APPEALS_BEDROCK_DRAFTING_ENABLED
        or settings.APPEALS_DRAFTING_PROVIDER != "bedrock"
    ):
        raise AppError(VALIDATION, "AI drafting is not enabled", 409)
    if action not in drafting.REVISION_INSTRUCTIONS:
        raise AppError(VALIDATION, "Unknown revision action", 422)
    locked = await session.execute(
        select(Appeal)
        .where(Appeal.id == appeal.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    appeal = locked.scalar_one()
    _require_editable(appeal)
    previous = await current_draft(session, appeal.id)
    if previous is None or previous.id != draft_id or previous.text_hash != text_hash:
        raise AppError(DRAFT_CHANGED, "The draft changed; review the latest version", 409)
    if appeal.status == AppealStatus.CONFIRMED or not draft_matches_facts(appeal, previous):
        raise AppError(DRAFT_CHANGED, "Regenerate the draft after changing the facts", 409)
    assert appeal.ground is not None and appeal.user_facts is not None
    try:
        result = await drafting.build_ai_draft(
            appeal.fields,
            appeal.ground,
            appeal.user_facts,
            appeal.answers or {},
            clock.utcnow().date(),
            revision_action=action,
            current_body=previous.body,
        )
    except drafting.DraftingFailure as exc:
        raise AppError(
            VALIDATION, "AI revision failed validation", 502, {"reason": exc.code}
        ) from exc
    except Exception as exc:
        raise AppError(VALIDATION, "AI revision is unavailable", 502) from exc
    revision = AppealDraft(
        appeal_id=appeal.id,
        version=previous.version + 1,
        body=result.body,
        text_hash=drafting.text_hash(result.body),
        citations=result.citations,
        edited_by_user=False,
        generation_metadata={
            **(previous.generation_metadata or {}),
            "provider": "bedrock",
            "generation_provider": "bedrock",
            "model_id": result.model_id,
            "requested_provider": "bedrock",
            "prompt_version": drafting.LEGAL_PROMPT_VERSION,
            "validation_status": "validated",
            "revision_action": action,
            "revision_of": str(previous.id),
            "previous_body": previous.body,
            "claims": result.claims,
            "selected_arguments": [
                claim["text"] for claim in result.claims if claim["kind"] == "argument"
            ],
            "supporting_fact_ids": result.supporting_fact_ids,
            "legal_source_ids": result.legal_source_ids,
            "verified_legal_sources": result.citations,
            "missing_information": result.missing_information,
            "conflicts": result.conflicts,
            "contradictions": result.conflicts,
            "warnings": result.warnings,
            "requires_user_confirmation": True,
            "token_usage": {
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
            },
            "estimated_cost_usd": result.estimated_cost_usd,
            "latency_ms": result.latency_ms,
        },
    )
    session.add(revision)
    appeal.status = AppealStatus.DRAFTED
    await session.commit()
    return revision


async def approve(
    session: AsyncSession, appeal: Appeal, draft_id: uuid.UUID, text_hash: str
) -> AppealDraft:
    """Approve the current draft. The draft id and text hash must be the latest ones, the facts
    must not have changed, and no placeholder may remain unfilled.
    """
    _require_editable(appeal)
    draft = await current_draft(session, appeal.id)
    if draft is None or draft.id != draft_id or draft.text_hash != text_hash:
        raise AppError(DRAFT_CHANGED, "The draft changed; review the latest version", 409)
    if not draft_matches_facts(appeal, draft):
        raise AppError(DRAFT_CHANGED, "Regenerate the draft after changing the facts", 409)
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
    notice_type: str | None = None,
    personal_confirmed: bool = False,
) -> dict[str, Any]:
    """Approved text → package for the user's browser. Status becomes ``pending_user_submit``: the
    user still has to press "send" on the site themselves."""
    if appeal.status == AppealStatus.SUBMITTED_BY_USER:
        raise AppError(INVALID_STATE, "The user already reported this appeal as submitted", 409)
    if not confirm:
        raise AppError(CONFIRMATION_REQUIRED, "Explicit confirmation is required", 422)
    if appeal.status not in (AppealStatus.APPROVED, AppealStatus.PENDING_USER_SUBMIT):
        raise AppError(INVALID_STATE, "Approve the draft first", 409)
    if target == autofill.MUNICIPAL:
        if notice_type not in {"fine_notice", "fine_decision"}:
            raise AppError(CONFIRMATION_REQUIRED, "Confirm the printed notice type", 422)
        from services.appeals_service.services.classification import TicketKind, classify_ticket

        fields = appeal.fields or {}
        classification = classify_ticket(
            authority=appeal.authority,
            violation_reason=(fields.get("violation_reason") or {}).get("value"),
            offense_code=(fields.get("violation_code") or {}).get("value"),
            inspector_note=(fields.get("inspector_note") or {}).get("value"),
            location=(fields.get("location") or {}).get("value"),
        )
        if appeal.authority != "tel_aviv" or classification.kind != TicketKind.SCOOTER:
            raise AppError(
                INVALID_STATE, "Only a Tel Aviv scooter notice can use this municipal adapter", 409
            )
    if target == autofill.AUTHORITY:
        if not authority_route_supported(appeal):
            raise AppError(
                INVALID_STATE,
                "Only a supported Tel Aviv municipal parking ticket can use this route",
                409,
            )
    draft = await current_draft(session, appeal.id)
    if draft is None or draft.approved_at is None or draft.text_hash != text_hash:
        raise AppError(DRAFT_CHANGED, "The approved text does not match", 409)
    if not draft_matches_facts(appeal, draft):
        raise AppError(DRAFT_CHANGED, "Regenerate the draft after changing the facts", 409)
    if target == autofill.AUTHORITY and (appeal.authority or "") not in autofill.PROFILES:
        raise AppError(
            NO_SITE_PROFILE, "No site profile for this authority; use the demo form", 422
        )
    if drafting.text_hash(draft.body) != text_hash:
        raise AppError(DRAFT_CHANGED, "The approved body has changed", 409)
    package = autofill.build_package(
        appeal_id=str(appeal.id),
        target=target,
        authority=appeal.authority,
        fields=appeal.fields or {},
        letter=draft.body,
        text_hash=draft.text_hash,
        full_name=full_name if target == autofill.DEMO else None,
        id_number=id_number if target == autofill.DEMO else None,
        personal_confirmed=personal_confirmed,
    )
    package.update(
        draft_id=str(draft.id),
        notice_type=notice_type,
        notice_id_confirmed=personal_confirmed and target == autofill.MUNICIPAL,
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
    """Record that the user says they sent the appeal on the authority's site. Returns (appeal,
    created).

    The user must confirm explicitly and give the confirmation number from the authority as proof.
    The appeal must be waiting for submission and have an approved draft. The status becomes
    "submitted by user", and the text hash and time are saved. Repeating the same request with the
    same key returns the earlier result (created is False); a different key gives a 409.
    """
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
    """Cancel an appeal (not one the user already submitted) and erase its stored ticket file."""
    if appeal.status == AppealStatus.SUBMITTED_BY_USER:
        raise AppError(INVALID_STATE, "A submitted appeal cannot be cancelled", 409)
    appeal.status = AppealStatus.CANCELLED
    doc = await get_document(session, appeal.id)
    if doc is not None and doc.ciphertext is not None:
        storage.wipe(doc)
    await session.commit()
    return appeal


async def delete_document(session: AsyncSession, appeal: Appeal) -> None:
    """Erase the stored ticket file."""
    doc = await get_document(session, appeal.id)
    if doc is not None and doc.ciphertext is not None:
        storage.wipe(doc)
        await session.commit()


async def read_document(session: AsyncSession, appeal: Appeal) -> tuple[str, bytes]:
    """The content type and decrypted content of the stored ticket file. 410 when it was deleted or
    its retention time has passed.
    """
    doc = await get_document(session, appeal.id)
    if doc is None or doc.ciphertext is None or doc.purge_after <= clock.utcnow():
        raise AppError(FILE_GONE, "The file was deleted", 410)
    return doc.content_type, storage.decrypt(doc.ciphertext)


async def list_mine(session: AsyncSession, user_id: uuid.UUID) -> list[Appeal]:
    """All the appeals of a user, newest first."""
    rows = await session.execute(
        select(Appeal).where(Appeal.user_id == user_id).order_by(Appeal.created_at.desc())
    )
    return list(rows.scalars())
