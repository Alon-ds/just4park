import asyncio
import base64
import html
import uuid
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.appeals_service.services import storage
from services.shared.models import Appeal, AppealDocument, AppealEvidenceDocument
from tests.appeals_service.conftest import (
    ANSWERS_BODY,
    FIELDS_BODY,
    GOOD_RAW,
    PDF,
    PNG,
    FakeExtractor,
    fill_placeholders,
    to_approved,
    to_draft,
    upload,
)


async def test_requires_auth(async_client) -> None:  # type: ignore[no-untyped-def]
    from services.appeals_service.main import app

    async with async_client(app) as anon:
        assert (await anon.get("/v1/appeals")).status_code == 401


async def test_meta_lists_grounds_and_authorities(client: httpx.AsyncClient) -> None:
    body = (await client.get("/v1/appeals/meta")).json()
    assert "signage_unclear" in {g["key"] for g in body["grounds"]}
    assert "tel_aviv" in {a["key"] for a in body["authorities"]}
    assert {a["key"] for a in body["authorities"]} == {"tel_aviv"}
    assert body["drafting_provider"] == "deterministic"
    assert (
        "\u05dc\u05d5\u05d7\u05e5 \u05e2\u05dc \u05e9\u05dc\u05d9\u05d7\u05d4 \u05d1\u05e2\u05e6\u05de\u05da"
        in body["disclaimer"]
    )


async def test_upload_extracts_fields_with_uncertainty(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor, db_session: AsyncSession
) -> None:
    resp = await upload(client)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "extracted"
    assert body["extraction_ok"] is True
    assert body["fields"]["ticket_number"]["value"] == "12345678"
    assert body["classification"]["kind"] == "regular_parking_ticket"
    assert body["classification"]["normalized_authority"] == "tel_aviv"
    assert body["classification"]["legal_procedure"] is None
    assert body["fields"]["vehicle_plate"]["uncertain"] is True
    assert body["document"]["deleted"] is False
    assert fake_extractor.calls == [("image/png", PNG)]
    # Stored encrypted: the ciphertext is not the plaintext and decrypts back.
    doc = (await db_session.execute(select(AppealDocument))).scalar_one()
    assert doc.ciphertext is not None and PNG not in doc.ciphertext
    assert storage.decrypt(doc.ciphertext) == PNG
    assert doc.purge_after - doc.uploaded_at == timedelta(days=90)


async def test_location_inference_persists_on_upload_and_refresh(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    fake_extractor.raw = {
        **GOOD_RAW,
        "authority": {"value": None, "confidence": 0.0},
        "location": {"value": "רחוב הרצל, תל אביב-יפו", "confidence": 0.98},
    }
    response = await upload(client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["fields"]["authority"]["source"] == "inferred_location"
    assert body["fields"]["authority"]["confidence"] is None
    refreshed = await client.get(f"/v1/appeals/{body['id']}")
    assert refreshed.json()["fields"]["authority"] == body["fields"]["authority"]
    assert len(fake_extractor.calls) == 1


async def test_existing_unconfirmed_appeal_infers_without_model_call(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor, db_session: AsyncSession
) -> None:
    body = (await upload(client)).json()
    appeal = await db_session.get(Appeal, body["id"])
    assert appeal is not None
    fields = dict(appeal.fields)
    fields["authority"] = {
        "value": None,
        "confidence": 0.0,
        "uncertain": True,
        "problem": "missing",
        "source": "extracted",
    }
    fields["location"] = {
        "value": "Tel Aviv-Yafo",
        "confidence": 0.95,
        "uncertain": False,
        "problem": None,
        "source": "extracted",
    }
    appeal.fields = fields
    await db_session.commit()
    calls = len(fake_extractor.calls)
    refreshed = await client.get(f"/v1/appeals/{body['id']}")
    refreshed_again = await client.get(f"/v1/appeals/{body['id']}")
    assert refreshed.json()["fields"]["authority"]["source"] == "inferred_location"
    assert refreshed.json()["fields"]["authority"]["confidence"] is None
    assert refreshed_again.json()["fields"]["authority"] == refreshed.json()["fields"]["authority"]
    assert len(fake_extractor.calls) == calls


async def test_conflicting_unsupported_issuer_and_tel_aviv_location_requires_review(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    fake_extractor.raw = {
        **GOOD_RAW,
        "authority": {"value": "משטרת ישראל", "confidence": 0.98},
        "location": {"value": "רחוב הרצל, תל אביב", "confidence": 0.95},
    }
    response = await upload(client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["fields"]["authority"]["value"] == "משטרת ישראל"
    assert body["fields"]["authority"]["problem"] == "unknown_authority"
    assert "authority_location_conflict" in body["review"]["warnings"]


async def test_conditional_questionnaire_answers_persist_and_gate_drafting(
    client: httpx.AsyncClient,
) -> None:
    created = (await upload(client)).json()
    aid = created["id"]
    assert (await client.put(f"/v1/appeals/{aid}/fields", json=FIELDS_BODY)).status_code == 200
    body = {
        "ground": "paid",
        "facts": "שילמתי באמצעות אמצעי התשלום שבחרתי.",
        "evidence": "אישור תשלום",
        "responses": {"paid": "no", "payment_evidence": "yes"},
    }
    saved = await client.put(f"/v1/appeals/{aid}/answers", json=body)
    assert saved.status_code == 200, saved.text
    response = saved.json()
    assert [item["key"] for item in response["review"]["questionnaire"]] == [
        "paid",
        "payment_evidence",
    ]
    assert response["review"]["can_draft"] is True
    assert response["responses"] == body["responses"]
    assert "האם יש קבלה או אסמכתה לתשלום?: yes" in response["case_summary"]
    refreshed = await client.get(f"/v1/appeals/{aid}")
    assert refreshed.json()["responses"] == body["responses"]


async def test_questionnaire_rejects_invalid_choice(client: httpx.AsyncClient) -> None:
    created = (await upload(client)).json()
    aid = created["id"]
    response = await client.put(
        f"/v1/appeals/{aid}/answers",
        json={"ground": "paid", "responses": {"paid": "maybe"}},
    )
    assert response.status_code == 422


async def test_evidence_upload_is_encrypted_private_retrievable_and_deletable(
    client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    appeal = (await upload(client)).json()
    response = await client.post(
        f"/v1/appeals/{appeal['id']}/evidence",
        files={"file": ("receipt.pdf", PDF, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    document = response.json()
    assert document["size_bytes"] == len(PDF)
    assert document["deleted"] is False
    stored = await db_session.get(AppealEvidenceDocument, document["id"])
    assert stored is not None and stored.ciphertext is not None
    assert PDF not in stored.ciphertext
    assert (
        await client.get(f"/v1/appeals/{appeal['id']}/evidence/{document['id']}")
    ).content == PDF
    assert (
        await other_client.get(f"/v1/appeals/{appeal['id']}/evidence/{document['id']}")
    ).status_code == 403
    assert (
        await client.delete(f"/v1/appeals/{appeal['id']}/evidence/{document['id']}")
    ).status_code == 204
    await db_session.refresh(stored)
    assert stored.ciphertext is None
    assert (
        await client.get(f"/v1/appeals/{appeal['id']}/evidence/{document['id']}")
    ).status_code == 404


async def test_evidence_upload_rejects_unsupported_content(client: httpx.AsyncClient) -> None:
    appeal = (await upload(client)).json()
    response = await client.post(
        f"/v1/appeals/{appeal['id']}/evidence",
        files={"file": ("notes.txt", b"not a supported evidence type", "text/plain")},
    )
    assert response.status_code == 415


async def test_confirmed_user_authority_is_never_overridden_by_get(
    client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    body = (await upload(client)).json()
    appeal = await db_session.get(Appeal, body["id"])
    assert appeal is not None
    fields = dict(appeal.fields)
    fields["authority"] = {
        "value": "jerusalem",
        "confidence": None,
        "uncertain": False,
        "problem": None,
        "source": "user",
    }
    fields["location"] = {
        "value": "Tel Aviv",
        "confidence": 0.9,
        "uncertain": False,
        "problem": None,
        "source": "extracted",
    }
    appeal.fields = fields
    appeal.authority = "jerusalem"
    appeal.status = "confirmed"
    await db_session.commit()
    refreshed = await client.get(f"/v1/appeals/{body['id']}")
    assert refreshed.json()["fields"]["authority"]["value"] == "jerusalem"
    assert refreshed.json()["fields"]["authority"]["source"] == "user"


async def test_all_11_fields_round_trip_through_db_api_and_draft(
    client: httpx.AsyncClient,
    fake_extractor: FakeExtractor,
    db_session: AsyncSession,
) -> None:
    uploaded = await upload(client)
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    aid = body["id"]

    expected_names = {
        "ticket_number",
        "authority",
        "violation_date",
        "violation_time",
        "violation_reason",
        "violation_code",
        "vehicle_plate",
        "location",
        "amount",
        "inspector_note",
        "payment_deadline",
    }
    assert expected_names <= set(body["fields"])
    assert body["fields"]["violation_time"]["value"] == "17:28"
    assert body["fields"]["violation_code"]["uncertain"] is True
    assert body["fields"]["inspector_note"]["uncertain"] is True
    assert body["fields"]["payment_deadline"]["value"] == "2027-01-31"

    stored = await db_session.get(Appeal, aid)
    assert stored is not None
    assert expected_names <= set(stored.fields)
    assert (
        stored.fields["violation_code"]["value"] == "\u05e1\u05e2\u05d9\u05e3 122 \u05d0. (\u05d1)"
    )
    assert stored.fields["payment_deadline"]["value"] == "2027-01-31"

    fetched = await client.get(f"/v1/appeals/{aid}")
    assert fetched.status_code == 200
    assert fetched.json()["fields"] == body["fields"]

    corrected = {
        **FIELDS_BODY,
        "inspector_note": "\u05d4\u05e2\u05e8\u05ea \u05e4\u05e7\u05d7 \u05e9\u05d0\u05d5\u05e9\u05e8\u05d4 \u05e2\u05dc \u05d9\u05d3\u05d9 \u05d4\u05de\u05e9\u05ea\u05de\u05e9",
    }
    confirmed = await client.put(f"/v1/appeals/{aid}/fields", json=corrected)
    assert confirmed.status_code == 200, confirmed.text
    confirmed_fields = confirmed.json()["fields"]
    assert expected_names <= set(confirmed_fields)
    assert confirmed_fields["inspector_note"]["source"] == "user"
    assert confirmed_fields["inspector_note"]["confidence"] == 1.0
    assert confirmed_fields["violation_time"]["source"] == "extracted"
    assert confirmed_fields["payment_deadline"]["source"] == "extracted"

    await db_session.refresh(stored)
    assert (
        stored.fields["inspector_note"]["value"]
        == "\u05d4\u05e2\u05e8\u05ea \u05e4\u05e7\u05d7 \u05e9\u05d0\u05d5\u05e9\u05e8\u05d4 \u05e2\u05dc \u05d9\u05d3\u05d9 \u05d4\u05de\u05e9\u05ea\u05de\u05e9"
    )
    assert stored.fields["inspector_note"]["source"] == "user"

    answers = await client.put(f"/v1/appeals/{aid}/answers", json=ANSWERS_BODY)
    assert answers.status_code == 200
    drafted = await client.post(f"/v1/appeals/{aid}/drafts")
    assert drafted.status_code == 201, drafted.text
    draft_body = drafted.json()["draft"]["body"]
    assert drafted.json()["draft"]["generation_metadata"]["provider"] == "deterministic"
    assert "17:28" in draft_body
    assert "\u05e1\u05e2\u05d9\u05e3 122 \u05d0. (\u05d1)" in draft_body
    assert (
        "\u05d4\u05e2\u05e8\u05ea \u05e4\u05e7\u05d7 \u05e9\u05d0\u05d5\u05e9\u05e8\u05d4 \u05e2\u05dc \u05d9\u05d3\u05d9 \u05d4\u05de\u05e9\u05ea\u05de\u05e9"
        in draft_body
    )


async def test_pdf_upload_supported(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    resp = await upload(client, PDF, "application/pdf")
    assert resp.status_code == 201
    assert fake_extractor.calls[0][0] == "application/pdf"


async def test_webp_upload_checks_container_before_extraction(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    webp = base64.b64decode("UklGRhoAAABXRUJQVlA4TA4AAAAvAAAAAAcQEf0PRET/Aw==")
    assert (await upload(client, webp, "image/webp")).status_code == 201
    assert (await upload(client, webp[:8] + b"WAVE" + webp[12:], "image/webp")).status_code == 415
    assert (await upload(client, webp[:-2], "image/webp")).status_code == 415
    assert fake_extractor.calls == [("image/webp", webp)]


async def test_rejects_bad_files(client: httpx.AsyncClient, fake_extractor: FakeExtractor) -> None:
    assert (await upload(client, b"hello", "text/plain")).status_code == 415
    assert (await upload(client, b"not a png", "image/png")).status_code == 415
    big = b"%PDF" + b"0" * storage.MAX_BYTES
    assert (await upload(client, big, "application/pdf")).status_code == 413
    assert fake_extractor.calls == []


async def test_extraction_failure_leaves_manual_entry(client: httpx.AsyncClient) -> None:
    from services.appeals_service.services import extraction

    extraction.set_extractor(FakeExtractor(fail=True))
    try:
        body = (await upload(client)).json()
    finally:
        extraction.set_extractor(None)
    assert body["status"] == "uploaded"
    assert body["extraction_ok"] is False
    assert all(f["uncertain"] for f in body["fields"].values())


async def test_failed_extraction_can_retry_the_stored_document(
    client: httpx.AsyncClient,
) -> None:
    from services.appeals_service.services import extraction
    from tests.appeals_service.conftest import FakeExtractor

    failing = FakeExtractor(fail=True)
    extraction.set_extractor(failing)
    try:
        uploaded = (await upload(client)).json()
        successful = FakeExtractor()
        extraction.set_extractor(successful)
        response = await client.post(f"/v1/appeals/{uploaded['id']}/extract")
    finally:
        extraction.set_extractor(None)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "extracted"
    assert body["extraction_ok"] is True
    assert body["fields"]["ticket_number"]["value"] == "12345678"
    assert successful.calls == [("image/png", PNG)]


async def test_failed_retry_does_not_erase_previous_extracted_values(
    client: httpx.AsyncClient,
) -> None:
    from services.appeals_service.services import extraction
    from tests.appeals_service.conftest import FakeExtractor

    extraction.set_extractor(FakeExtractor())
    try:
        uploaded = await upload(client)
        assert uploaded.status_code == 201
        before = uploaded.json()
        extraction.set_extractor(FakeExtractor(fail=True))
        retried = await client.post(f"/v1/appeals/{before['id']}/extract")
        after = retried.json()
        persisted = (await client.get(f"/v1/appeals/{before['id']}")).json()
    finally:
        extraction.set_extractor(None)

    assert retried.status_code == 200
    assert after["status"] == "extracted"
    assert after["extraction_ok"] is True
    assert after["fields"] == before["fields"]
    assert persisted["fields"] == before["fields"]


async def test_applicant_identity_manual_confirmation_persists_and_is_private(
    client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    fake_extractor: FakeExtractor,
) -> None:
    uploaded = await upload(client)
    assert uploaded.status_code == 201
    aid = uploaded.json()["id"]
    invalid = await client.put(
        f"/v1/appeals/{aid}/fields",
        json={**FIELDS_BODY, "applicant_id_number": "000000019"},
    )
    assert invalid.status_code == 422
    confirmed = await client.put(
        f"/v1/appeals/{aid}/fields",
        json={
            **FIELDS_BODY,
            "applicant_full_name": "ישראל ישראלי",
            "applicant_id_number": "000000018",
            "vehicle_owner_name": "אדם אחר",
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    fields = confirmed.json()["fields"]
    assert fields["applicant_id_number"]["value"] == "000000018"
    assert fields["applicant_id_number"]["source"] == "user"
    assert fields["vehicle_owner_name"]["value"] == "אדם אחר"
    assert (await client.get(f"/v1/appeals/{aid}")).json()["fields"] == fields
    assert (await other_client.get(f"/v1/appeals/{aid}")).status_code == 403
    legacy_update = await client.put(f"/v1/appeals/{aid}/fields", json=FIELDS_BODY)
    assert legacy_update.status_code == 200
    assert legacy_update.json()["fields"]["applicant_id_number"]["value"] == "000000018"


async def test_document_is_private_to_owner(
    client: httpx.AsyncClient, other_client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    aid = (await upload(client)).json()["id"]
    own = await client.get(f"/v1/appeals/{aid}/document")
    assert own.status_code == 200 and own.content == PNG
    assert own.headers["cache-control"] == "no-store"
    assert (await other_client.get(f"/v1/appeals/{aid}/document")).status_code == 403
    assert (await other_client.get(f"/v1/appeals/{aid}")).status_code == 403


async def test_user_can_delete_document(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    aid = (await upload(client)).json()["id"]
    assert (await client.delete(f"/v1/appeals/{aid}/document")).status_code == 204
    assert (await client.get(f"/v1/appeals/{aid}/document")).status_code == 410
    assert (await client.get(f"/v1/appeals/{aid}")).json()["document"]["deleted"] is True


async def test_purge_wipes_files_after_retention(
    client: httpx.AsyncClient,
    fake_extractor: FakeExtractor,
    db_session: AsyncSession,
    frozen_clock: dict,  # type: ignore[type-arg]
) -> None:
    aid = (await upload(client)).json()["id"]
    evidence = await client.post(
        f"/v1/appeals/{aid}/evidence",
        files={"file": ("receipt.pdf", PDF, "application/pdf")},
    )
    assert evidence.status_code == 201
    assert await storage.purge_expired(db_session) == 0
    frozen_clock["now"] += timedelta(days=90)
    assert (await client.get(f"/v1/appeals/{aid}/document")).status_code == 410
    assert await storage.purge_expired(db_session) == 2
    doc = (await db_session.execute(select(AppealDocument))).scalar_one()
    await db_session.refresh(doc)
    assert doc.ciphertext is None and doc.deleted_at is not None
    evidence_doc = (await db_session.execute(select(AppealEvidenceDocument))).scalar_one()
    await db_session.refresh(evidence_doc)
    assert evidence_doc.ciphertext is None and evidence_doc.deleted_at is not None


async def test_manual_correction_marks_user_source(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    aid = (await upload(client)).json()["id"]
    resp = await client.put(f"/v1/appeals/{aid}/fields", json=FIELDS_BODY)
    assert resp.status_code == 200
    fields = resp.json()["fields"]
    assert resp.json()["status"] == "confirmed"
    assert fields["vehicle_plate"] == {
        "value": "1234567",
        "confidence": 1.0,
        "uncertain": False,
        "problem": None,
        "source": "user",
        "validation_status": "user_confirmed",
    }
    assert fields["ticket_number"]["source"] == "extracted"  # unchanged, but now confirmed
    assert fields["ticket_number"]["uncertain"] is False


async def test_future_date_rejected(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    aid = (await upload(client)).json()["id"]
    body = {**FIELDS_BODY, "violation_date": "2030-01-01"}
    assert (await client.put(f"/v1/appeals/{aid}/fields", json=body)).status_code == 422


async def test_draft_requires_confirmed_fields_and_answers(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    aid = (await upload(client)).json()["id"]
    resp = await client.post(f"/v1/appeals/{aid}/drafts")
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "INVALID_STATE"
    await client.put(f"/v1/appeals/{aid}/fields", json=FIELDS_BODY)
    resp = await client.post(f"/v1/appeals/{aid}/drafts")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CLARIFICATION_NEEDED"
    assert resp.json()["error"]["details"]["questions"][0]["key"] == "ground"


async def test_parking_facts_only_does_not_require_duplicate_other_answer(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    aid = (await upload(client)).json()["id"]
    assert (await client.put(f"/v1/appeals/{aid}/fields", json=FIELDS_BODY)).status_code == 200
    saved = await client.put(
        f"/v1/appeals/{aid}/answers",
        json={
            "grounds": [],
            "facts": "התמרור במקום לא היה ברור לי.",
            "responses": {},
            "evidence": "",
        },
    )
    assert saved.status_code == 200
    assert saved.json()["review"]["can_draft"] is True
    assert "other_ground" not in {item["key"] for item in saved.json()["review"]["questionnaire"]}
    assert (await client.post(f"/v1/appeals/{aid}/drafts")).status_code == 201


async def test_unknown_ground_rejected(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    aid = (await upload(client)).json()["id"]
    body = {**ANSWERS_BODY, "ground": "made_up"}
    assert (await client.put(f"/v1/appeals/{aid}/answers", json=body)).status_code == 422


async def test_full_flow_to_user_submission(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    drafted = await to_draft(client)
    assert drafted["status"] == "drafted"
    draft = drafted["draft"]
    assert draft["version"] == 1 and draft["approved"] is False
    assert draft["generation_metadata"]["provider"] == "deterministic"
    assert draft["generation_metadata"]["requested_provider"] == "deterministic"
    assert draft["unfilled_placeholders"] == []
    assert drafted["review"]["route"]["id"] == "tlv-route"
    assert drafted["review"]["deadline"] is None
    assert drafted["autofill_sites"] == ["demo", "authority"]

    # The online narrative contains no identity placeholders; identity remains in form fields.
    aid = drafted["id"]
    resp = await client.post(
        f"/v1/appeals/{aid}/approve",
        json={"draft_id": draft["id"], "text_hash": draft["text_hash"]},
    )
    assert resp.status_code == 200, resp.text
    approved = resp.json()
    assert approved["status"] == "approved"
    final = approved["draft"]
    assert final["edited_by_user"] is False and final["approved"] is True

    # Cannot report a submission before the form was opened.
    report = {"idempotency_key": "k1", "confirmation_number": "DEMO-123456", "confirm": True}
    resp = await client.post(f"/v1/appeals/{aid}/mark-submitted", json=report)
    assert resp.status_code == 409

    # Opening the filled form needs explicit confirmation and the approved text.
    fill = {"text_hash": final["text_hash"], "target": "demo", "confirm": False}
    resp = await client.post(f"/v1/appeals/{aid}/autofill", json=fill)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "CONFIRMATION_REQUIRED"
    resp = await client.post(
        f"/v1/appeals/{aid}/autofill", json={**fill, "confirm": True, "text_hash": "0" * 64}
    )
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "DRAFT_CHANGED"

    resp = await client.post(
        f"/v1/appeals/{aid}/autofill",
        json={
            **fill,
            "confirm": True,
            "full_name": "\u05d9\u05e9\u05e8\u05d0\u05dc \u05d9\u05e9\u05e8\u05d0\u05dc\u05d9",
            "id_number": "123456782",
        },
    )
    assert resp.status_code == 200, resp.text
    pkg = resp.json()
    assert pkg["never_submit"] is True and pkg["is_demo"] is True
    assert pkg["start_url"].endswith("/v1/appeals/demo-form")
    values = {f["key"]: f["value"] for f in pkg["fields"]}
    assert values["ticket_number"] == "12345678"
    assert values["id_number"] == "123456782"
    assert values["letter"] == final["body"]
    state = (await client.get(f"/v1/appeals/{aid}")).json()
    assert state["status"] == "pending_user_submit"
    assert state["autofill_target"] == "demo"
    assert "123456782" not in str(state)  # the ID number given for the form is never stored

    # Evidence (a confirmation number) and confirmation are required.
    resp = await client.post(
        f"/v1/appeals/{aid}/mark-submitted", json={**report, "confirmation_number": ""}
    )
    assert resp.status_code == 422
    resp = await client.post(f"/v1/appeals/{aid}/mark-submitted", json={**report, "confirm": False})
    assert resp.status_code == 422

    first = await client.post(f"/v1/appeals/{aid}/mark-submitted", json=report)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["status"] == "submitted_by_user"
    assert body["submission_reference"] == "DEMO-123456"
    replay = await client.post(f"/v1/appeals/{aid}/mark-submitted", json=report)
    assert replay.status_code == 200
    other = await client.post(
        f"/v1/appeals/{aid}/mark-submitted", json={**report, "idempotency_key": "k2"}
    )
    assert other.status_code == 409
    # After submission nothing can change.
    assert (await client.put(f"/v1/appeals/{aid}/fields", json=FIELDS_BODY)).status_code == 409
    assert (await client.post(f"/v1/appeals/{aid}/cancel")).status_code == 409
    resp = await client.post(f"/v1/appeals/{aid}/autofill", json={**fill, "confirm": True})
    assert resp.status_code == 409


async def test_authority_target_uses_real_site_profile(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    approved = await to_approved(client)
    resp = await client.post(
        f"/v1/appeals/{approved['id']}/autofill",
        json={"text_hash": approved["draft"]["text_hash"], "target": "authority", "confirm": True},
    )
    assert resp.status_code == 200
    pkg = resp.json()
    assert pkg["is_demo"] is False
    assert pkg["start_url"] == "https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel"
    assert pkg["verified_fields"] is False


async def test_synthetic_scooter_draft_has_no_parking_route_or_plate_requirement(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    aid = (await upload(client)).json()["id"]
    fields = {
        **FIELDS_BODY,
        "violation_reason": "רכיבה על קורקינט בשביל אופניים או במעבר הולכי רגל",
        "vehicle_plate": None,
    }
    updated = await client.put(f"/v1/appeals/{aid}/fields", json=fields)
    assert updated.status_code == 200, updated.text
    assert updated.json()["classification"]["kind"] == "scooter_ticket"
    assert updated.json()["review"]["route"] is None
    assert updated.json()["autofill_sites"] == ["demo", "municipal"]
    answers = await client.put(
        f"/v1/appeals/{aid}/answers",
        json={
            "facts": "ההבחנה בין שביל האופניים למעבר הולכי הרגל לא הייתה ברורה לי.",
            "grounds": [],
            "evidence": "",
            "responses": {},
        },
    )
    assert answers.status_code == 200, answers.text
    assert answers.json()["review"]["can_draft"] is True
    assert answers.json()["review"]["questionnaire"] == []
    drafted = await client.post(f"/v1/appeals/{aid}/drafts")
    assert drafted.status_code == 201, drafted.text
    body = drafted.json()["draft"]["body"]
    assert "שביל האופניים למעבר הולכי הרגל" in body
    assert "דוח חניה" not in body
    assert drafted.json()["draft"]["generation_metadata"]["provider"] == "deterministic"
    first = drafted.json()["draft"]
    edited = await client.put(
        f"/v1/appeals/{aid}/drafts/current",
        json={"body": body + "\nאבקש לבחון את התיאור שמסרתי."},
    )
    assert edited.status_code == 200
    assert edited.json()["draft"]["version"] == first["version"] + 1
    assert edited.json()["draft"]["approved"] is False
    stale = await client.post(
        f"/v1/appeals/{aid}/approve",
        json={"draft_id": first["id"], "text_hash": first["text_hash"]},
    )
    assert stale.status_code == 409
    latest = edited.json()["draft"]
    approved = await client.post(
        f"/v1/appeals/{aid}/approve",
        json={"draft_id": latest["id"], "text_hash": latest["text_hash"]},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["draft"]["approved"] is True
    refreshed = await client.get(f"/v1/appeals/{aid}")
    assert refreshed.json()["draft"]["text_hash"] == latest["text_hash"]
    assert refreshed.json()["status"] == "approved"
    authority_autofill = await client.post(
        f"/v1/appeals/{aid}/autofill",
        json={"text_hash": latest["text_hash"], "target": "authority", "confirm": True},
    )
    assert authority_autofill.status_code == 409
    payload = {"text_hash": latest["text_hash"], "target": "municipal", "confirm": True}
    assert (await client.post(f"/v1/appeals/{aid}/autofill", json=payload)).status_code == 422
    pkg = (
        await client.post(
            f"/v1/appeals/{aid}/autofill", json={**payload, "notice_type": "fine_decision"}
        )
    ).json()
    assert pkg["draft_id"] == latest["id"] and pkg["adapter"] == "municipal_scooter"
    assert next(f["value"] for f in pkg["fields"] if f["key"] == "letter") == latest["body"]


async def test_legacy_parking_answers_are_archived_not_drafted_for_scooter(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor, db_session: AsyncSession
) -> None:
    aid = (await upload(client)).json()["id"]
    assert (await client.put(f"/v1/appeals/{aid}/fields", json=FIELDS_BODY)).status_code == 200
    assert (await client.put(f"/v1/appeals/{aid}/answers", json=ANSWERS_BODY)).status_code == 200
    scooter_fields = {
        **FIELDS_BODY,
        "violation_reason": "רכיבה על קורקינט במדרכה",
        "vehicle_plate": None,
    }
    before = await client.put(f"/v1/appeals/{aid}/fields", json=scooter_fields)
    assert "ground:parking_only" in {q["key"] for q in before.json()["review"]["questions"]}
    facts = "ההבחנה בין שביל האופניים למעבר הולכי הרגל לא הייתה ברורה לי."
    saved = await client.put(
        f"/v1/appeals/{aid}/answers",
        json={"grounds": [], "facts": facts, "evidence": "", "responses": {}},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["review"]["can_draft"] is True
    assert saved.json()["grounds"] == ["other"]
    assert saved.json()["responses"] == {}
    assert "חניה" not in saved.json()["case_summary"]
    record = await db_session.get(Appeal, uuid.UUID(aid))
    assert record is not None
    assert record.answers["legacy_answers"]["grounds"] == ["signage_unclear"]
    assert "sign_visible" in record.answers["legacy_answers"]["responses"]
    drafted = await client.post(f"/v1/appeals/{aid}/drafts")
    assert drafted.status_code == 201, drafted.text
    assert facts in drafted.json()["draft"]["body"]
    assert "התמרור היה מוסתר" not in drafted.json()["draft"]["body"]


async def test_unsupported_authority_cannot_start_unverified_draft(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    resp = await upload(client)
    aid = resp.json()["id"]
    await client.put(
        f"/v1/appeals/{aid}/fields",
        json={
            **FIELDS_BODY,
            "authority": "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05d0\u05d9\u05dc\u05ea",
        },
    )
    await client.put(f"/v1/appeals/{aid}/answers", json=ANSWERS_BODY)
    response = await client.post(f"/v1/appeals/{aid}/drafts")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CLARIFICATION_NEEDED"
    assert "classification:unsupported" in {
        question["key"] for question in response.json()["error"]["details"]["questions"]
    }


async def test_demo_form_is_served_and_labelled(client: httpx.AsyncClient) -> None:
    resp = await client.get("/v1/appeals/demo-form")
    assert resp.status_code == 200
    rendered = html.unescape(resp.text)
    assert "\u05d8\u05d5\u05e4\u05e1 \u05d4\u05d3\u05d2\u05de\u05d4" in rendered
    assert (
        "\u05d0\u05d9\u05e0\u05d5 \u05d0\u05ea\u05e8 \u05e9\u05dc \u05e8\u05e9\u05d5\u05ea"
        in rendered
    )


async def test_editing_draft_clears_approval(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    approved = await to_approved(client)
    aid = approved["id"]
    old = approved["draft"]
    resp = await client.put(
        f"/v1/appeals/{aid}/drafts/current",
        json={"body": old["body"] + "\n\u05ea\u05d5\u05e1\u05e4\u05ea."},
    )
    assert resp.json()["status"] == "drafted"
    assert resp.json()["draft"]["approved"] is False
    # The old approved hash can no longer be used to submit.
    resp = await client.post(
        f"/v1/appeals/{aid}/autofill",
        json={"text_hash": old["text_hash"], "target": "demo", "confirm": True},
    )
    assert resp.status_code == 409
    # Approving a stale draft id is refused.
    resp = await client.post(
        f"/v1/appeals/{aid}/approve", json={"draft_id": old["id"], "text_hash": old["text_hash"]}
    )
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "DRAFT_CHANGED"


async def test_duplicate_draft_generation_returns_same_version(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    original = await to_draft(client)
    response = await client.post(f"/v1/appeals/{original['id']}/drafts")
    assert response.status_code == 201, response.text
    retry = response.json()["draft"]
    assert retry["id"] == original["draft"]["id"]
    assert retry["version"] == original["draft"]["version"]


async def test_mocked_ai_revision_versions_draft_and_invalidates_approval(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor, monkeypatch
) -> None:
    from services.appeals_service.services import drafting
    from services.shared.config import settings

    approved = await to_approved(client)
    previous = approved["draft"]
    monkeypatch.setattr(settings, "APPEALS_BEDROCK_DRAFTING_ENABLED", True)
    monkeypatch.setattr(settings, "APPEALS_DRAFTING_PROVIDER", "bedrock")
    observed: dict = {}

    async def mock_revision(*_args, **kwargs):
        observed.update(kwargs)
        return drafting.ValidatedAIDraft(
            body="אבקש לבחון מחדש את נסיבות הדוח כפי שתיארתי בפנייתי.",
            claims=[],
            supporting_fact_ids=[],
            legal_source_ids=[],
            missing_information=[],
            conflicts=[],
            warnings=[],
            requires_user_confirmation=True,
            citations=[],
            input_tokens=100,
            output_tokens=40,
        )

    monkeypatch.setattr(drafting, "build_ai_draft", mock_revision)
    url = f"/v1/appeals/{approved['id']}/drafts/revise"
    response = await client.post(
        url,
        json={
            "action": "shorten",
            "draft_id": previous["id"],
            "text_hash": previous["text_hash"],
        },
    )
    assert response.status_code == 201, response.text
    revised = response.json()["draft"]
    assert observed["revision_action"] == "shorten"
    assert observed["current_body"] == previous["body"]
    assert revised["version"] == previous["version"] + 1
    assert not revised["approved"]
    assert revised["generation_metadata"]["provider"] == "bedrock"
    assert revised["generation_metadata"]["prompt_version"] == drafting.LEGAL_PROMPT_VERSION
    assert (
        await client.post(
            url,
            json={
                "action": "shorten",
                "draft_id": previous["id"],
                "text_hash": previous["text_hash"],
            },
        )
    ).status_code == 409


async def test_bedrock_failure_uses_accurately_labelled_fallback_once(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor, monkeypatch
) -> None:
    from services.appeals_service.services import drafting
    from services.shared.config import settings

    original = await to_draft(client)
    monkeypatch.setattr(settings, "APPEALS_BEDROCK_DRAFTING_ENABLED", True)
    monkeypatch.setattr(settings, "APPEALS_DRAFTING_PROVIDER", "bedrock")

    async def fail(*_args, **_kwargs):
        raise drafting.DraftingFailure("provider_timeout")

    monkeypatch.setattr(drafting, "build_ai_draft", fail)
    fallback_response = await client.post(
        f"/v1/appeals/{original['id']}/drafts", json={"provider": "bedrock"}
    )
    assert fallback_response.status_code == 201, fallback_response.text
    fallback = fallback_response.json()["draft"]
    assert fallback["generation_metadata"]["provider"] == "deterministic_fallback"
    assert fallback["generation_metadata"]["requested_provider"] == "bedrock"
    assert fallback["generation_metadata"]["fallback_reason"] == "provider_timeout"
    assert fallback["body"] == original["draft"]["body"]

    async def unexpected_second_call(*_args, **_kwargs):
        raise AssertionError("duplicate generation must reuse the prior result")

    monkeypatch.setattr(drafting, "build_ai_draft", unexpected_second_call)
    duplicate = await client.post(
        f"/v1/appeals/{original['id']}/drafts", json={"provider": "bedrock"}
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["draft"]["id"] == fallback["id"]


async def test_changing_fields_after_approval_requires_new_draft(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    approved = await to_approved(client)
    aid = approved["id"]
    resp = await client.put(
        f"/v1/appeals/{aid}/fields",
        json={
            **FIELDS_BODY,
            "location": "\u05d0\u05d1\u05df \u05d2\u05d1\u05d9\u05e8\u05d5\u05dc 5",
        },
    )
    assert resp.json()["status"] == "confirmed"
    assert resp.json()["draft"] is None
    resp = await client.post(
        f"/v1/appeals/{aid}/autofill",
        json={"text_hash": approved["draft"]["text_hash"], "target": "demo", "confirm": True},
    )
    assert resp.status_code == 409


async def test_saving_unchanged_answers_preserves_approval(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    approved = await to_approved(client)
    response = await client.put(f"/v1/appeals/{approved['id']}/answers", json=ANSWERS_BODY)
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert response.json()["draft"]["approved"] is True


async def test_changing_answers_invalidates_approval(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    approved = await to_approved(client)
    response = await client.put(
        f"/v1/appeals/{approved['id']}/answers",
        json={**ANSWERS_BODY, "facts": "התמרור היה מכוסה בענפים בעת החניה."},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"
    assert response.json()["draft"] is None


async def test_outdated_draft_is_hidden_and_cannot_be_approved_or_edited(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    approved = await to_approved(client)
    aid = approved["id"]
    old = approved["draft"]
    changed = await client.put(
        f"/v1/appeals/{aid}/answers",
        json={**ANSWERS_BODY, "facts": "תיאור חדש ושונה של נסיבות החניה."},
    )
    assert changed.status_code == 200
    assert changed.json()["status"] == "confirmed"
    assert changed.json()["draft"] is None
    assert (
        await client.post(
            f"/v1/appeals/{aid}/approve",
            json={"draft_id": old["id"], "text_hash": old["text_hash"]},
        )
    ).status_code == 409
    assert (
        await client.put(
            f"/v1/appeals/{aid}/drafts/current",
            json={"body": old["body"] + " תיקון."},
        )
    ).status_code == 409
    renewed = await client.post(f"/v1/appeals/{aid}/drafts")
    assert renewed.status_code == 201
    assert renewed.json()["draft"]["version"] == old["version"] + 1
    assert renewed.json()["draft"]["approved"] is False


async def test_duplicate_file_upload_refused(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    first = (await upload(client)).json()
    resp = await upload(client)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "DUPLICATE_APPEAL"
    assert resp.json()["error"]["details"]["existing_appeal_id"] == first["id"]


async def test_duplicate_ticket_number_refused_until_cancelled(
    client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    a = (await upload(client, PNG + b"a")).json()["id"]
    b = (await upload(client, PNG + b"b")).json()["id"]
    assert (await client.put(f"/v1/appeals/{a}/fields", json=FIELDS_BODY)).status_code == 200
    resp = await client.put(f"/v1/appeals/{b}/fields", json=FIELDS_BODY)
    assert resp.status_code == 409
    assert resp.json()["error"]["details"]["existing_appeal_id"] == a
    # Authority given as free text normalizes to the same key: still a duplicate.
    resp = await client.put(
        f"/v1/appeals/{b}/fields",
        json={
            **FIELDS_BODY,
            "authority": "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1-\u05d9\u05e4\u05d5",
        },
    )
    assert resp.status_code == 409
    cancelled = await client.post(f"/v1/appeals/{a}/cancel")
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["document"]["deleted"] is True
    assert (await client.put(f"/v1/appeals/{b}/fields", json=FIELDS_BODY)).status_code == 200


async def test_other_users_may_appeal_same_ticket_number(
    client: httpx.AsyncClient, other_client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    a = (await upload(client)).json()["id"]
    b = (await upload(other_client)).json()["id"]
    assert (await client.put(f"/v1/appeals/{a}/fields", json=FIELDS_BODY)).status_code == 200
    assert (await other_client.put(f"/v1/appeals/{b}/fields", json=FIELDS_BODY)).status_code == 200


async def test_db_unique_index_blocks_concurrent_duplicates(
    db_session: AsyncSession, client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    import pytest
    from sqlalchemy.exc import IntegrityError

    a = (await upload(client, PNG + b"a")).json()["id"]
    b = (await upload(client, PNG + b"b")).json()["id"]
    rows = (await db_session.execute(select(Appeal))).scalars().all()
    assert {str(r.id) for r in rows} == {a, b}
    for r in rows:
        r.ticket_number, r.authority = "999999", "tel_aviv"
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_list_mine_only_shows_own(
    client: httpx.AsyncClient, other_client: httpx.AsyncClient, fake_extractor: FakeExtractor
) -> None:
    await upload(client)
    await asyncio.sleep(0)
    assert len((await client.get("/v1/appeals")).json()) == 1
    assert (await other_client.get("/v1/appeals")).json() == []


def test_fill_placeholders_helper() -> None:
    assert "[" not in fill_placeholders(
        "[\u05e9\u05dd \u05de\u05dc\u05d0] [\u05de\u05e1\u05e4\u05e8 \u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea]"
    )


async def test_other_user_cannot_modify_or_delete_appeal(
    client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    fake_extractor: FakeExtractor,
) -> None:
    """A different authenticated user must not access or mutate another user's appeal."""
    aid = (await upload(client)).json()["id"]

    # Read appeal
    assert (await other_client.get(f"/v1/appeals/{aid}")).status_code == 403

    # Modify confirmed ticket fields
    assert (
        await other_client.put(
            f"/v1/appeals/{aid}/fields",
            json=FIELDS_BODY,
        )
    ).status_code == 403

    # Retry AI extraction
    assert (await other_client.post(f"/v1/appeals/{aid}/extract")).status_code == 403

    # Generate a draft
    assert (await other_client.post(f"/v1/appeals/{aid}/drafts")).status_code == 403

    # Read original uploaded document
    assert (await other_client.get(f"/v1/appeals/{aid}/document")).status_code == 403

    # Delete original uploaded document
    assert (await other_client.delete(f"/v1/appeals/{aid}/document")).status_code == 403

    # Cancel appeal
    assert (await other_client.post(f"/v1/appeals/{aid}/cancel")).status_code == 403

    # Verify owner still has access and the attack changed nothing.
    own = await client.get(f"/v1/appeals/{aid}")
    assert own.status_code == 200

    own_document = await client.get(f"/v1/appeals/{aid}/document")
    assert own_document.status_code == 200
    assert own_document.content == PNG


async def test_user_correction_replaces_extracted_value_in_draft(
    client: httpx.AsyncClient,
    fake_extractor: FakeExtractor,
) -> None:
    """Corrected fields must appear in the draft, not the original extracted values."""
    resp = await upload(client)
    assert resp.status_code == 201
    aid = resp.json()["id"]

    corrected_plate = "555-66-777"
    corrected_fields = {**FIELDS_BODY, "vehicle_plate": corrected_plate}
    assert (await client.put(f"/v1/appeals/{aid}/fields", json=corrected_fields)).status_code == 200

    # Verify source tracking
    appeal = (await client.get(f"/v1/appeals/{aid}")).json()
    plate = appeal["fields"]["vehicle_plate"]
    assert plate["value"] == corrected_plate
    assert plate["source"] == "user"

    # Complete flow to draft
    assert (await client.put(f"/v1/appeals/{aid}/answers", json=ANSWERS_BODY)).status_code == 200
    resp = await client.post(f"/v1/appeals/{aid}/drafts")
    assert resp.status_code == 201
    draft_body = resp.json()["draft"]["body"]
    assert corrected_plate in draft_body, "Draft must use the corrected plate"
    assert "12-345-67" not in draft_body, "Draft must not use the original extracted plate"


async def test_payment_deadline_not_used_as_appeal_deadline(
    client: httpx.AsyncClient,
    fake_extractor: FakeExtractor,
) -> None:
    """payment_deadline from extraction must NOT become the appeal deadline in the draft."""
    resp = await upload(client)
    assert resp.status_code == 201
    aid = resp.json()["id"]

    fields_with_deadline = {**FIELDS_BODY, "payment_deadline": "2099-12-31"}
    assert (
        await client.put(f"/v1/appeals/{aid}/fields", json=fields_with_deadline)
    ).status_code == 200
    assert (await client.put(f"/v1/appeals/{aid}/answers", json=ANSWERS_BODY)).status_code == 200
    resp = await client.post(f"/v1/appeals/{aid}/drafts")
    assert resp.status_code == 201
    draft_body = resp.json()["draft"]["body"]
    assert "2099" not in draft_body, "payment_deadline must not appear as appeal deadline"
    assert resp.json()["review"]["deadline"] is None
