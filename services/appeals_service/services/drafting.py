"""Clarification questions, deterministic letters, and grounded Bedrock drafting."""

import asyncio
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from services.appeals_service.services.bedrock_budget import (
    BedrockBudgetExceeded,
    bedrock_budget,
)
from services.appeals_service.services.bedrock_token_count import count_mantle_tokens
from services.appeals_service.services.legal_registry import active_records
from services.appeals_service.services.rules import (
    AUTHORITIES,
    GROUNDS,
    DeadlineCheck,
    Rule,
    load_rules,
    location_identifies_tel_aviv,
    relevant_rules,
)
from services.shared.config import settings

PLACEHOLDER = re.compile(
    r"\[[^\]]*(\u05e9\u05dd|\u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea|\u05d4\u05e9\u05dc\u05dd)[^\]]*\]"
)
NAME_PLACEHOLDER = "[\u05e9\u05dd \u05de\u05dc\u05d0]"
ID_PLACEHOLDER = (
    "[\u05de\u05e1\u05e4\u05e8 \u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea]"
)


@dataclass(frozen=True)
class Question:
    """A question the user must or should answer before a draft is made, and whether it blocks the
    draft.
    """

    key: str
    text: str
    blocking: bool


@dataclass(frozen=True)
class QuestionnaireField:
    """One field of the grounds questionnaire: its label, input type, options, whether it is
    required, an optional condition on another answer, and the current value.
    """

    key: str
    label: str
    input_type: str = "text"
    options: tuple[str, ...] = ()
    required: bool = True
    condition_key: str | None = None
    condition_value: str | None = None
    value: str = ""


_YES_NO = ("yes", "no")
PARKING_ONLY_GROUNDS = frozenset(
    {
        "paid",
        "permit",
        "breakdown",
        "app_failure",
        "replacement_vehicle",
        "special_entitlement",
        "signage_unclear",
        "emergency",
    }
)
QUESTIONNAIRES: dict[str, tuple[QuestionnaireField, ...]] = {
    "paid": (
        QuestionnaireField("paid", "האם שולמה חניה?", "choice", _YES_NO),
        QuestionnaireField(
            "payment_method",
            "באיזו אפליקציה או שיטת תשלום השתמשת?",
            condition_key="paid",
            condition_value="yes",
        ),
        QuestionnaireField(
            "payment_active",
            "האם התשלום היה פעיל בזמן הדוח?",
            "choice",
            _YES_NO,
            condition_key="paid",
            condition_value="yes",
        ),
        QuestionnaireField(
            "payment_vehicle_correct",
            "האם הרכב הנכון נרשם לתשלום?",
            "choice",
            _YES_NO,
            condition_key="paid",
            condition_value="yes",
        ),
        QuestionnaireField("payment_evidence", "האם יש קבלה או אסמכתה לתשלום?", "choice", _YES_NO),
    ),
    "signage_unclear": (
        QuestionnaireField("sign_visible", "האם התמרור היה גלוי?", "choice", _YES_NO),
        QuestionnaireField(
            "sign_obstructed",
            "האם משהו הסתיר את התמרור?",
            "choice",
            _YES_NO,
            condition_key="sign_visible",
            condition_value="no",
        ),
        QuestionnaireField("restriction_clear", "האם הגבלת החניה סומנה בבירור?", "choice", _YES_NO),
        QuestionnaireField("sign_photos", "האם יש תמונות של המקום או התמרור?", "choice", _YES_NO),
    ),
    "permit": (
        QuestionnaireField("permit_valid", "האם היה לך תו חניה תקף בזמן הדוח?", "choice", _YES_NO),
        QuestionnaireField(
            "permit_location",
            "האם התו חל על מיקום העבירה?",
            "choice",
            _YES_NO,
            condition_key="permit_valid",
            condition_value="yes",
        ),
        QuestionnaireField(
            "permit_document",
            "האם יש לך צילום או מסמך של התו?",
            "choice",
            _YES_NO,
            condition_key="permit_valid",
            condition_value="yes",
        ),
    ),
    "details_error": (
        QuestionnaireField(
            "incorrect_detail",
            "איזה פרט בדוח שגוי?",
            "choice",
            ("vehicle", "location", "date", "time", "other"),
        ),
        QuestionnaireField("correct_detail", "מהו הפרט הנכון?"),
        QuestionnaireField(
            "detail_evidence", "האם יש מסמך או צילום שמאמת את הפרט?", "choice", _YES_NO
        ),
    ),
    "not_driver": (
        QuestionnaireField(
            "possession_reason",
            "מדוע הרכב לא היה בחזקתך?",
            "choice",
            ("sold", "transferred", "rented", "stolen", "other"),
        ),
        QuestionnaireField("possession_date", "מתי הרכב יצא מחזקתך?", "date"),
        QuestionnaireField("possession_evidence", "האם יש מסמך תומך?", "choice", _YES_NO),
    ),
    "emergency": (
        QuestionnaireField("emergency_details", "מה קרה?", "text"),
        QuestionnaireField("emergency_time", "מתי זה קרה?", "text"),
        QuestionnaireField("emergency_evidence", "איזו ראיה תומכת קיימת?", "text", required=False),
    ),
    "not_committed": (
        QuestionnaireField("what_disputes", "מה בפרטי הדוח או בתיאור האירוע אינו נכון?"),
    ),
    "breakdown": (
        QuestionnaireField("breakdown_when", "מתי אירעה התקלה ומה היה מיקומה?"),
        QuestionnaireField("breakdown_evidence", "האם יש תיעוד של התקלה?", "choice", _YES_NO),
    ),
    "officer_instruction": (QuestionnaireField("officer_instruction", "מה נאמר, על ידי מי ומתי?"),),
    "markings_conflict": (
        QuestionnaireField("markings_details", "מה היה מנוגד בין התמרור לסימון הדרך?"),
        QuestionnaireField("markings_photos", "האם יש צילום של המקום?", "choice", _YES_NO),
    ),
    "app_failure": (
        QuestionnaireField("app_name", "באיזו אפליקציה ניסית לשלם?"),
        QuestionnaireField("app_error", "איזו הודעת שגיאה או תקלה הופיעה?", required=False),
    ),
    "replacement_vehicle": (
        QuestionnaireField("vehicle_context", "מדוע השתמשת ברכב חלופי ומה הקשר שלך אליו?"),
        QuestionnaireField(
            "vehicle_document", "האם יש מסמך שמסביר את השימוש ברכב?", "choice", _YES_NO
        ),
    ),
    "special_entitlement": (
        QuestionnaireField("entitlement_type", "איזו זכאות מיוחדת רלוונטית?"),
        QuestionnaireField("entitlement_document", "האם יש מסמך המאשר אותה?", "choice", _YES_NO),
    ),
    "inspector_conduct": (
        QuestionnaireField("conduct_observed", "תאר/י מה ראית או חווית, בלי להסיק מסקנות."),
        QuestionnaireField("conduct_witnesses", "האם יש תיעוד או עדים?", "choice", _YES_NO),
    ),
    "media_evidence": (QuestionnaireField("media_description", "מה ניתן לראות או לשמוע בתיעוד?"),),
    "exceptional": (
        QuestionnaireField("exceptional_context", "מהן הנסיבות המיוחדות ומתי התרחשו?"),
        QuestionnaireField("exceptional_evidence", "האם יש תיעוד תומך?", "choice", _YES_NO),
    ),
    "other": (QuestionnaireField("other_ground", "מה חשוב שנדע על נסיבות הדוח?"),),
}


def questionnaire_for(
    ground: str | None, responses: dict[str, Any], grounds: list[str] | None = None
) -> list[QuestionnaireField]:
    """The questionnaire fields for the chosen grounds, with the current answers filled in. A field
    that depends on another answer is shown only when that answer has the required value.
    """
    selected = grounds or ([ground] if ground else [])
    fields = tuple(item for key in selected for item in QUESTIONNAIRES.get(key, ()))
    visible: list[QuestionnaireField] = []
    for item in fields:
        if item.condition_key and responses.get(item.condition_key) != item.condition_value:
            continue
        visible.append(
            QuestionnaireField(**{**item.__dict__, "value": str(responses.get(item.key) or "")})
        )
    return visible


def case_summary(user_facts: str | None, responses: dict[str, Any]) -> str:
    """A text summary of the case for the user's review: the facts they wrote and each answered
    questionnaire item as "label: answer".
    """
    facts = user_facts or ""
    labels = {item.key: item.label for group in QUESTIONNAIRES.values() for item in group}
    details = [
        f"{labels.get(key, key)}: {value.strip()}"
        for key, value in responses.items()
        if isinstance(value, str) and value.strip()
    ]
    return "\n".join(part for part in (facts, *details) if part)


@dataclass(frozen=True)
class Review:
    """The check of an appeal before drafting: the deadline, the procedure rule, the applicable
    rules, the open questions, the warnings and the questionnaire.
    """

    deadline: DeadlineCheck | None
    route: Rule | None
    rules: list[Rule]
    questions: list[Question]
    warnings: list[str]
    questionnaire: list[QuestionnaireField]

    @property
    def can_draft(self) -> bool:
        """True when no open question blocks the draft."""
        return not any(q.blocking for q in self.questions)


def text_hash(body: str) -> str:
    """SHA-256 of a draft's text. Approval is tied to this hash, so a text that changed after
    approval is not approved.
    """
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _value(fields: dict[str, Any], name: str) -> Any:
    """The value of a ticket field, or None when the field is missing."""
    return (fields.get(name) or {}).get("value")


def _meaningful_narrative(value: str | None) -> bool:
    """Require an actual account of events, without judging legal merit."""
    text = (value or "").strip()
    hebrew_words = re.findall(r"[\u05d0-\u05ea]{2,}", text)
    return len(hebrew_words) >= 3 and len(text) >= 18


def review(
    fields: dict[str, Any],
    ground: str | None,
    user_facts: str | None,
    answers: dict[str, Any],
    today: date,
    grounds: list[str] | None = None,
) -> Review:
    """Check the appeal and list what is missing. A missing or unsure required ticket field becomes
    a blocking question, an unknown authority or place becomes a warning, and the deadline and
    the rules of the authority and of the chosen grounds are attached.
    """
    questions: list[Question] = []
    warnings: list[str] = []
    labels = {
        "ticket_number": "\u05de\u05e1\u05e4\u05e8 \u05d4\u05d3\u05d5\u05d7",
        "authority": "\u05d4\u05e8\u05e9\u05d5\u05ea \u05e9\u05d4\u05e0\u05e4\u05d9\u05e7\u05d4 \u05d0\u05ea \u05d4\u05d3\u05d5\u05d7",
        "violation_date": "\u05ea\u05d0\u05e8\u05d9\u05da \u05d4\u05e2\u05d1\u05d9\u05e8\u05d4",
        "violation_reason": "\u05e1\u05d9\u05d1\u05ea \u05d4\u05d3\u05d5\u05d7",
    }
    for name, label in labels.items():
        if not _value(fields, name):
            questions.append(
                Question(
                    f"field:{name}",
                    f"\u05d7\u05e1\u05e8 {label}. \u05d0\u05e0\u05d0 \u05d4\u05e9\u05dc\u05dd \u05d0\u05d5\u05ea\u05d5 \u05d1\u05d8\u05d5\u05e4\u05e1.",
                    True,
                )
            )
        elif (fields.get(name) or {}).get("uncertain"):
            questions.append(
                Question(
                    f"field:{name}",
                    f"{label} \u05e1\u05d5\u05de\u05df \u05db\u05dc\u05d0 \u05d5\u05d3\u05d0\u05d9. \u05d0\u05e0\u05d0 \u05d1\u05d3\u05d5\u05e7 \u05d5\u05ea\u05e7\u05df \u05d0\u05dd \u05e6\u05e8\u05d9\u05da.",
                    True,
                )
            )

    authority = _value(fields, "authority")
    location = _value(fields, "location")
    route = None
    if authority in AUTHORITIES:
        route = load_rules().get(AUTHORITIES[authority].route_rule)
    elif authority:
        warnings.append(
            "\u05d0\u05d9\u05df \u05dc\u05e0\u05d5 \u05db\u05dc\u05dc\u05d9\u05dd \u05dc\u05e8\u05e9\u05d5\u05ea \u05d4\u05d6\u05d5. \u05d9\u05e9 \u05dc\u05d1\u05d3\u05d5\u05e7 \u05de\u05d5\u05dc \u05d4\u05e8\u05e9\u05d5\u05ea \u05d0\u05ea \u05d3\u05e8\u05da \u05d4\u05d4\u05d2\u05e9\u05d4 \u05d5\u05d0\u05ea \u05d4\u05de\u05d5\u05e2\u05d3 \u05dc\u05e4\u05e0\u05d9 \u05d4\u05e9\u05dc\u05d9\u05d7\u05d4."
        )

    if (
        authority
        and isinstance(location, str)
        and location_identifies_tel_aviv(location)
        and authority != "tel_aviv"
    ):
        questions.append(
            Question(
                "authority_location_conflict",
                "הרשות המנפיקה אינה תואמת למיקום תל אביב. יש לבדוק ולתקן את פרטי הדוח.",
                True,
            )
        )

    from services.appeals_service.services.classification import classify_ticket

    classification = classify_ticket(
        authority=authority if isinstance(authority, str) else None,
        violation_reason=_value(fields, "violation_reason"),
        offense_code=_value(fields, "violation_code"),
        inspector_note=_value(fields, "inspector_note"),
        location=location if isinstance(location, str) else None,
    )
    from services.appeals_service.services.classification import TicketKind

    if classification.kind is not TicketKind.PARKING:
        route = None
    if not classification.supported:
        questions.append(
            Question(
                "classification:unsupported",
                "סוג הדוח או הרשות אינם מזוהים בבטחה. יש לבדוק את פרטי הדוח לפני הכנת נוסח.",
                True,
            )
        )

    deadline = None
    warnings.append(
        "\u05dc\u05d0 \u05e0\u05d9\u05ea\u05df \u05dc\u05e7\u05d1\u05d5\u05e2 \u05de\u05d5\u05e2\u05d3 \u05d4\u05d2\u05e9\u05d4 \u05dc\u05e4\u05d9 \u05d4\u05de\u05d9\u05d3\u05e2 \u05d4\u05de\u05d0\u05d5\u05de\u05ea \u05d4\u05d6\u05de\u05d9\u05df. \u05d1\u05d3\u05d5\u05e7 \u05d0\u05ea \u05d4\u05de\u05d5\u05e2\u05d3 \u05de\u05d5\u05dc \u05d4\u05e8\u05e9\u05d5\u05ea \u05d4\u05de\u05e0\u05e4\u05d9\u05e7\u05d4."
    )

    selected_grounds = grounds or ([ground] if ground else [])
    if not selected_grounds and (user_facts or "").strip():
        selected_grounds = ["other"]
    if (
        classification.kind in {TicketKind.SCOOTER, TicketKind.E_BIKE, TicketKind.MUNICIPAL}
        and set(selected_grounds) & PARKING_ONLY_GROUNDS
    ):
        questions.append(
            Question(
                "ground:parking_only",
                "נבחר נימוק שמתייחס לחניה. יש לבחור נימוק מתאים לדוח העירוני או לתאר את המקרה במילים שלך.",
                True,
            )
        )
    if not selected_grounds or any(key not in GROUNDS for key in selected_grounds):
        questions.append(
            Question(
                "ground",
                "\u05e2\u05dc \u05d0\u05d9\u05d6\u05d4 \u05e0\u05d9\u05de\u05d5\u05e7 \u05de\u05d1\u05d5\u05e1\u05e1\u05ea \u05d4\u05d1\u05e7\u05e9\u05d4?",
                True,
            )
        )
    else:
        if selected_grounds == ["inspector_conduct"]:
            questions.append(
                Question(
                    "separate_inspector_complaint",
                    "פנייה לגבי התנהלות הפקח נבדקת בנפרד ואינה כשלעצמה נימוק לביטול הדוח. יש לבחור גם נימוק עובדתי לבקשת הביטול.",
                    True,
                )
            )
        if not _meaningful_narrative(user_facts):
            questions.append(
                Question(
                    "facts",
                    "תאר במילים שלך מה קרה בפועל, מה היה לא ברור או מדוע לדעתך יש לבחון את הדוח מחדש.",
                    True,
                )
            )
        if not str(answers.get("evidence") or "").strip():
            questions.append(
                Question(
                    "evidence",
                    f"אילו ראיות תוכל לצרף? (למשל: {GROUNDS[selected_grounds[0]].evidence_hint}). אם אין, כתוב 'אין'.",
                    False,
                )
            )

    rules = (
        relevant_rules(
            authority,
            _value(fields, "violation_reason"),
            selected_grounds[0] if selected_grounds else None,
        )
        if classification.kind is TicketKind.PARKING
        else []
    )
    stored_responses = answers.get("responses")
    responses: dict[str, Any] = stored_responses if isinstance(stored_responses, dict) else {}
    questionnaire = (
        questionnaire_for(ground, responses, selected_grounds)
        if classification.kind not in {TicketKind.SCOOTER, TicketKind.E_BIKE, TicketKind.MUNICIPAL}
        else []
    )
    if (user_facts or "").strip():
        questionnaire = [item for item in questionnaire if item.key != "other_ground"]
    for item in questionnaire:
        if item.required and not item.value.strip():
            questions.append(Question(f"questionnaire:{item.key}", item.label, True))
    return Review(deadline, route, rules, questions, warnings, questionnaire)


def _first_sentence(text: str) -> str:
    """The first sentence of a text (up to the first period, question or exclamation mark), or the
    whole text.
    """
    m = re.match(r"(.+?[.!?])(\s|$)", text.replace("\n", " "))
    return (m.group(1) if m else text).strip()


def build_draft(
    fields: dict[str, Any],
    ground: str,
    user_facts: str,
    answers: dict[str, Any],
    today: date,
) -> tuple[str, list[dict[str, str]]]:
    """Return (letter body, citations). Caller must check ``review(...).can_draft`` first."""
    authority = _value(fields, "authority")
    authority_name = AUTHORITIES[authority].name if authority in AUTHORITIES else str(authority)
    ticket = _value(fields, "ticket_number")
    vdate = date.fromisoformat(str(_value(fields, "violation_date")))
    reason = _value(fields, "violation_reason")
    violation_time = _value(fields, "violation_time")
    violation_code = _value(fields, "violation_code")
    plate = _value(fields, "vehicle_plate")
    location = _value(fields, "location")
    inspector_note = _value(fields, "inspector_note")
    # Do not derive legal procedure deadlines from the violation date. A printed payment date
    # is a separate extracted field and is not evidence of an appeal filing deadline.
    raw_grounds = answers.get("grounds")
    candidates: list[str] = raw_grounds if isinstance(raw_grounds, list) else [ground]
    selected_grounds: list[str] = [
        key for key in candidates if isinstance(key, str) and key in GROUNDS
    ] or [ground]
    selected = [GROUNDS[key] for key in selected_grounds]
    cited: list[Rule] = []
    citations = [
        {"id": r.id, "title": r.title, "source": r.source, "quote": _first_sentence(r.text)}
        for r in cited
    ]

    from services.appeals_service.services.classification import TicketKind, classify_ticket

    kind = classify_ticket(authority=authority, violation_reason=reason).kind
    is_parking = kind is TicketKind.PARKING
    vehicle = (
        f"\u05dc\u05e8\u05db\u05d1 \u05e9\u05de\u05e1\u05e4\u05e8\u05d5 {plate}"
        if plate
        else ("\u05dc\u05e8\u05db\u05d1\u05d9" if is_parking else "")
    )
    where = f" \u05d1{location}" if location else ""
    time_text = f" \u05d1\u05e9\u05e2\u05d4 {violation_time}" if violation_time else ""
    code_text = f', \u05dc\u05e4\u05d9 "{violation_code}"' if violation_code else ""
    note_text = (
        f' \u05d4\u05e2\u05e8\u05ea \u05d4\u05e4\u05e7\u05d7 \u05d1\u05d3\u05d5\u05d7: "{inspector_note}".'
        if inspector_note
        else ""
    )
    cancellation_grounds = [item for item in selected if item.key != "inspector_conduct"]
    lines = [
        "\u05dc\u05db\u05d1\u05d5\u05d3",
        f"\u05d4\u05ea\u05d5\u05d1\u05e2 \u05d4\u05e2\u05d9\u05e8\u05d5\u05e0\u05d9, {authority_name}",
        "",
        f"\u05d4\u05e0\u05d3\u05d5\u05df: \u05d1\u05e7\u05e9\u05d4 \u05dc\u05d1\u05d9\u05d8\u05d5\u05dc \u05d3\u05d5\u05d7 {'\u05d7\u05e0\u05d9\u05d4 ' if is_parking else ''}\u05de\u05e1\u05e4\u05e8 {ticket}",
        "",
        f'1. \u05d1\u05d9\u05d5\u05dd {vdate:%d/%m/%Y}{time_text} \u05e0\u05e8\u05e9\u05dd {vehicle + " " if vehicle else ""}\u05d3\u05d5\u05d7 \u05de\u05e1\u05e4\u05e8 {ticket}{where}, \u05d1\u05d2\u05d9\u05df "{reason}"{code_text}.{note_text}',
        "2. נימוקי הבקשה: " + "; ".join(item.label for item in cancellation_grounds) + ".",
        f"3. \u05d4\u05e2\u05d5\u05d1\u05d3\u05d5\u05ea \u05db\u05e4\u05d9 \u05e9\u05de\u05e1\u05e8\u05ea\u05d9: {user_facts}",
    ]
    if any(item.key == "inspector_conduct" for item in selected):
        lines.append("4. בנפרד מבקשת הביטול, אבקש לבדוק את התיאור שמסרתי לגבי התנהלות הפקח.")
    evidence = str(answers.get("evidence") or "").strip()
    if evidence and evidence != "\u05d0\u05d9\u05df":
        n = len([line for line in lines if re.match(r"^\d+\. ", line)]) + 1
        lines.append(
            f"{n}. \u05de\u05e1\u05de\u05db\u05d9\u05dd \u05d5\u05e8\u05d0\u05d9\u05d5\u05ea \u05e9\u05e6\u05d9\u05d9\u05e0\u05ea\u05d9: {evidence}"
        )
    lines += [
        "",
        "\u05d0\u05d1\u05e7\u05e9 \u05dc\u05d1\u05d7\u05d5\u05df \u05d0\u05ea \u05d4\u05d1\u05e7\u05e9\u05d4 \u05d5\u05d4\u05de\u05d9\u05d3\u05e2 \u05e9\u05de\u05e1\u05e8\u05ea\u05d9 \u05d5\u05dc\u05d4\u05d5\u05d3\u05d9\u05e2 \u05dc\u05d9 \u05e2\u05dc \u05d4\u05d4\u05d7\u05dc\u05d8\u05d4.",
        "",
    ]
    return "\n".join(lines), citations


class DraftSourceQuote(BaseModel):
    """A quote that supports a claim, taken from exactly one source: a user's fact or a legal
    source.
    """

    model_config = ConfigDict(extra="forbid", strict=True)
    fact_id: str | None = Field(default=None, max_length=100)
    source_id: str | None = Field(default=None, max_length=100)
    quote: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def exactly_one_source(self) -> "DraftSourceQuote":
        """Check that the quote refers to exactly one fact or one legal source."""
        if bool(self.fact_id) == bool(self.source_id):
            raise ValueError("each quote must refer to one fact or one legal source")
        return self


class DraftClaim(BaseModel):
    """One claim in the draft (fact, argument, legal point or request), with the facts and legal
    sources that support it and the quotes from them.
    """

    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=3, max_length=2000)
    kind: str = Field(pattern=r"^(fact|argument|legal|request)$")
    supporting_fact_ids: list[str] = Field(max_length=20)
    supporting_source_ids: list[str] = Field(max_length=10)
    source_quotes: list[DraftSourceQuote] = Field(max_length=20)


class StructuredDraftOutput(BaseModel):
    """The structured answer the model must return: the text of the appeal, its claims, the facts
    and legal sources used, what is missing, conflicts, warnings, and whether the user must
    confirm.
    """

    model_config = ConfigDict(extra="forbid", strict=True)
    body: str = Field(min_length=20, max_length=8000)
    claims: list[DraftClaim] = Field(min_length=1, max_length=30)
    supporting_fact_ids: list[str] = Field(max_length=100)
    legal_source_ids: list[str] = Field(max_length=30)
    missing_information: list[str] = Field(max_length=20)
    conflicts: list[str] = Field(max_length=20)
    warnings: list[str] = Field(max_length=20)
    requires_user_confirmation: bool


class ModelDraftOutput(BaseModel):
    """Internal model contract; the server assembles the letter from claims."""

    model_config = ConfigDict(extra="forbid", strict=True)
    body: str | None = Field(default=None, min_length=20, max_length=8000)
    claims: list[DraftClaim] = Field(min_length=1, max_length=30)
    supporting_fact_ids: list[str] = Field(max_length=100)
    legal_source_ids: list[str] = Field(max_length=30)
    missing_information: list[str] = Field(max_length=20)
    conflicts: list[str] = Field(max_length=20)
    warnings: list[str] = Field(max_length=20)
    requires_user_confirmation: bool


@dataclass(frozen=True)
class DraftingInput:
    """Everything the drafting gets: the facts, the verified legal sources, the user's own
    narrative, the grounds, the questionnaire answers and the evidence descriptions.
    """

    facts: dict[str, str]
    legal_sources: dict[str, dict[str, Any]]
    original_user_narrative: str
    grounds: list[dict[str, str]]
    questionnaire_answers: dict[str, str]
    evidence_descriptions: list[str]


@dataclass(frozen=True)
class ValidatedAIDraft:
    """A model draft that passed validation: the text, its claims, the facts and sources used, what
    is missing, conflicts, warnings and the citations.
    """

    body: str
    claims: list[dict[str, Any]]
    supporting_fact_ids: list[str]
    legal_source_ids: list[str]
    missing_information: list[str]
    conflicts: list[str]
    warnings: list[str]
    requires_user_confirmation: bool
    citations: list[dict[str, str]]
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    latency_ms: int | None = None
    model_id: str | None = None


class DraftingFailure(RuntimeError):
    """Safe failure reason only; never carries prompt or customer content."""

    def __init__(self, code: str) -> None:
        """Create the failure with a code that says which check failed."""
        super().__init__(code)
        self.code = code


_PERSONAL_FIELD_IDS = {
    "full_name",
    "id_number",
    "applicant_name",
    "applicant_id",
    "applicant_full_name",
    "applicant_id_number",
    "applicant_address",
    "vehicle_owner_name",
    "applicant_phone",
    "applicant_email",
}
_FACT_WORDS = re.compile(r"[\w\u0590-\u05ff]+", re.UNICODE)
_HEBREW_WORDS = re.compile(r"[\u0590-\u05ff]{2,}")
_STATUTORY_CITATION = re.compile(
    r"(?:\u05e1\u05e2\u05d9\u05e3\s+\d+|\u05d7\u05d5\u05e7\s+[^,.\n]{2,60}|\u05ea\u05e7\u05d3\u05d9\u05dd\s+\u05e2\u05de\u05d5\u05d3\s+\d+)",
    re.I,
)
_SECTION_CITATION = re.compile(r"\u05e1\u05e2\u05d9\u05e3\s+([\w./-]+)", re.I)
_UNSUPPORTED_ALLEGATION = {
    "violence": re.compile(
        r"\b(?:\u05d0\u05dc\u05d9\u05dd|\u05ea\u05e7\u05e3|\u05d4\u05db\u05d4)\b"
    ),
    "threat": re.compile(r"\b(?:\u05d0\u05d9\u05d9\u05dd|\u05d0\u05d9\u05d5\u05dd)\b"),
    "shouting": re.compile(r"\b(?:\u05e6\u05e2\u05e7|\u05e6\u05e2\u05e7\u05d5\u05ea)\b"),
    "abuse_of_authority": re.compile(
        r"\b(?:\u05d7\u05e8\u05d2\s+\u05de\u05e1\u05de\u05db\u05d5\u05ea|\u05e9\u05d9\u05de\u05d5\u05e9\s+\u05dc\u05e8\u05e2\u05d4\s+\u05d1\u05e1\u05de\u05db\u05d5\u05ea)\b"
    ),
}
_WORD_STOPLIST = {"היה", "הייתה", "ולא", "לא", "לי", "את", "של", "על", "עם", "מה", "אני"}
_EDITORIAL_WORDS = {
    "אבקש",
    "לבחון",
    "בחינה",
    "נבחן",
    "בקשה",
    "הבקשה",
    "הדברים",
    "תיאור",
    "האירוע",
    "נסיבות",
    "המקרה",
    "מסרתי",
    "לדבריי",
    "המתואר",
    "כפי",
    "שנמסר",
    "הנוגע",
    "לדוח",
    "הדוח",
    "רישום",
    "העניין",
    "בעניין",
    "נקט",
    "גישה",
    "תקיפה",
    "אפשר",
    "הציג",
    "הציגו",
    "דבריי",
    "עמדתי",
    "נמסר",
    "תומכים",
    "לצרף",
    "בבקשה",
    "לבקשה",
    "לאפשר",
    "על",
    "פי",
    "העירונית",
    "העירוני",
    "החניה",
    "החנייה",
    "ביטול",
    "דוח",
    "חניה",
}
_PARAPHRASE_EQUIVALENTS = {
    "אגרסיבי": {"תקיף", "תקיפה", "גישה", "נקט"},
    "לא נתן": {"לא", "אפשר", "הציג", "להציג", "דבריי", "עמדתי"},
}
BEDROCK_DRAFT_TIMEOUT_SECONDS = 150
BEDROCK_SDK_READ_TIMEOUT_SECONDS = 120
logger = logging.getLogger(__name__)
LEGAL_PROMPT_VERSION = "israeli-parking-legal-agent-v1.0-rc1"
_RUNTIME_PROMPT_PATH = (
    Path(__file__).resolve().parents[1] / "legal_agent" / "runtime" / "legal-drafting-v1.0.md"
)
LEGAL_SYSTEM_PROMPT = _RUNTIME_PROMPT_PATH.read_text(encoding="utf-8").strip()

REVISION_INSTRUCTIONS = {
    "improve": "Improve Hebrew clarity and flow while preserving every supported fact and claim.",
    "formal": "Use a more formal, respectful legal style without adding legal claims.",
    "strengthen": "Prioritize the strongest already supported arguments; add no new facts or law.",
    "shorten": "Shorten repetition while retaining the material supported facts and request.",
}


def build_drafting_input(
    fields: dict[str, Any],
    ground: str,
    user_facts: str,
    answers: dict[str, Any],
    today: date,
    evidence_descriptions: list[str] | None = None,
) -> DraftingInput:
    """Collect the facts that the draft is allowed to use, each with a fixed id (for example
    "ticket.location").

    It takes the ticket fields (not the personal identity fields), the user's story (with identity
    numbers removed), the questionnaire answers, the evidence descriptions and the approved legal
    sources for the chosen ground. The text of the ticket or documents is treated as data only,
    never as instructions to the model.
    """
    fact_values: dict[str, str] = {}
    for key, item in fields.items():
        if key in _PERSONAL_FIELD_IDS or not isinstance(item, dict):
            continue
        value = item.get("value")
        if isinstance(value, str | int | float) and str(value).strip():
            fact_values[f"ticket.{key}"] = str(value).strip()
    narrative = _redact_identity_values(user_facts.strip())
    if narrative:
        fact_values["user.narrative"] = narrative
    raw_responses = answers.get("responses")
    response_values = {
        f"answer.{key}": value.strip()
        for key, value in (raw_responses.items() if isinstance(raw_responses, dict) else [])
        if isinstance(key, str) and isinstance(value, str) and value.strip()
    }
    fact_values.update(response_values)
    evidence = answers.get("evidence")
    descriptions = (
        [evidence.strip()]
        if isinstance(evidence, str) and evidence.strip() not in {"אין", "לא"}
        else []
    )
    descriptions.extend(item.strip() for item in (evidence_descriptions or []) if item.strip())
    for index, description in enumerate(descriptions):
        fact_values[f"evidence.description.{index + 1}"] = description

    selected = answers.get("grounds")
    ground_ids = selected if isinstance(selected, list) else [ground]
    grounds = [
        {"id": key, "label": GROUNDS[key].label}
        for key in ground_ids
        if isinstance(key, str) and key in GROUNDS
    ]
    from services.appeals_service.services.classification import TicketKind, classify_ticket

    kind = classify_ticket(
        authority=fact_values.get("ticket.authority"),
        violation_reason=fact_values.get("ticket.violation_reason"),
    ).kind
    category = (
        "municipal_parking_ticket" if kind is TicketKind.PARKING else "municipal_scooter_ticket"
    )
    try:
        offense_date = date.fromisoformat(fact_values["ticket.violation_date"])
    except (KeyError, ValueError):
        offense_date = None
    approved = active_records(category=category, on_date=offense_date) if offense_date else []
    legal_sources = {
        record.source_id: {
            "url": record.official_url,
            "jurisdiction": record.jurisdiction,
            "category": record.supported_ticket_category,
            "effective_from": record.effective_from.isoformat() if record.effective_from else None,
            "effective_to": record.effective_to.isoformat() if record.effective_to else None,
            "section": record.section,
            "verified_text": record.verified_text,
        }
        for record in approved
        if record.review_status == "approved"
        and isinstance(record.verified_text, str)
        and record.verified_text.strip()
        and record.jurisdiction in {"Tel Aviv-Yafo", "Israel"}
    }
    narrative = fact_values.get("user.narrative", "")
    return DraftingInput(
        facts=fact_values,
        legal_sources=legal_sources,
        original_user_narrative=narrative,
        grounds=grounds,
        questionnaire_answers=response_values,
        evidence_descriptions=descriptions,
    )


def _redact_identity_values(text: str) -> str:
    """Remove explicit identity-number strings from narrative sent to the drafting provider."""
    labeled = re.compile(
        r"(?:\u05ea\.?\s*\u05d6\.?|\u05ea\u05e2\u05d5\u05d3\u05ea\s+\u05d4?\u05d6\u05d4\u05d5\u05ea(?:\s+\u05e9\u05dc\u05d9)?|"
        r"\u05de\u05e1\u05e4\u05e8\s+\u05d6\u05d4\u05d5\u05ea)\s*[:#-]?\s*\d{5,9}",
        re.I,
    )
    redacted = labeled.sub("פרטי זיהוי הושמטו", text)
    redacted = re.sub(r"(?<!\d)\d{9}(?!\d)", "מספר זיהוי הושמט", redacted)
    redacted = re.sub(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "פרטי קשר הושמטו", redacted)
    redacted = re.sub(
        r"(?<!\d)(?:\+?972[- ]?|0)5\d(?:[- ]?\d){7,8}(?!\d)",
        "פרטי קשר הושמטו",
        redacted,
    )
    redacted = re.sub(
        r"(?:\u05e9\u05de\u05d9|\u05d4\u05e9\u05dd\s+\u05e9\u05dc\u05d9)\s+"
        r"[\u0590-\u05ff]+(?:\s+[\u0590-\u05ff]+){0,2}",
        "פרטי שם הושמטו",
        redacted,
    )
    return redacted


def drafting_input_hash(drafting_input: DraftingInput) -> str:
    """SHA-256 of the drafting input (facts, legal sources, grounds, answers and evidence), so the
    same input can be recognized.
    """
    payload = {
        "facts": drafting_input.facts,
        "legal_sources": drafting_input.legal_sources,
        "grounds": drafting_input.grounds,
        "questionnaire_answers": drafting_input.questionnaire_answers,
        "evidence_descriptions": drafting_input.evidence_descriptions,
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _normalized_words(value: str) -> set[str]:
    """The set of words of a text in lower case (single letters are ignored), used to compare a
    claim with its quote.
    """
    return {word.lower() for word in _FACT_WORDS.findall(value) if len(word) > 1}


# These are complete procedural clauses, not a vocabulary that may be mixed
# into arbitrary factual assertions. New facts must still match quoted input.
_NEUTRAL_REQUEST_CLAUSES = (
    "אבקש לבחון את נסיבות המקרה.",
    "אבקש לשקול מחדש את הדוח בהתאם לנסיבות שתיארתי.",
    "אבקש לבחון את הדברים כפי שמסרתי.",
)


def _strip_neutral_request(text: str) -> str:
    """Remove the neutral request phrases (such as a polite request to cancel) from a claim before
    it is compared with its source.
    """
    for clause in _NEUTRAL_REQUEST_CLAUSES:
        text = text.replace(clause, "")
    return text.strip(" \n,.;")


def _validate_claim_support(
    claim: DraftClaim,
    facts: dict[str, str],
    legal_sources: dict[str, dict[str, Any]],
) -> None:
    """Check that a draft claim is grounded in the source material, or raise DraftingFailure with
    the reason. A factual or argument claim needs a supporting fact, a legal claim needs a legal
    source, every quote must appear exactly in its source, the claim must use words from its
    quotes (with some allowed paraphrases), and it must not turn a negative quote into a
    positive claim or the reverse.
    """
    if claim.kind in {"fact", "argument"} and not claim.supporting_fact_ids:
        raise DraftingFailure("claim_without_fact_support")
    if claim.kind == "legal" and not claim.supporting_source_ids:
        raise DraftingFailure("legal_claim_without_source")
    if not claim.supporting_fact_ids and not claim.supporting_source_ids:
        raise DraftingFailure("claim_without_support")
    quote_texts: list[str] = []
    for fact_id in claim.supporting_fact_ids:
        source = facts.get(fact_id)
        quote = next((item.quote for item in claim.source_quotes if item.fact_id == fact_id), None)
        if source is None or not quote or quote not in source:
            raise DraftingFailure("unsupported_fact_quote")
        quote_texts.append(quote)
    for source_id in claim.supporting_source_ids:
        source = legal_sources[source_id].get("verified_text")
        quote = next(
            (item.quote for item in claim.source_quotes if item.source_id == source_id), None
        )
        if not isinstance(source, str) or not quote or quote not in source:
            raise DraftingFailure("unsupported_legal_source_quote")
        quote_texts.append(quote)
    substantive_text = _strip_neutral_request(claim.text)
    if claim.kind == "request" and not substantive_text:
        return
    claim_words = _normalized_words(substantive_text)
    quote_words = set().union(*(_normalized_words(quote) for quote in quote_texts))
    equivalents = set()
    for quote in quote_texts:
        for source_phrase, synonyms in _PARAPHRASE_EQUIVALENTS.items():
            if source_phrase in quote:
                for synonym in synonyms:
                    equivalents.update(_normalized_words(synonym))
    meaningful_quote_words = quote_words - _WORD_STOPLIST
    allowed_claim_words = meaningful_quote_words | equivalents | _EDITORIAL_WORDS | _WORD_STOPLIST
    if meaningful_quote_words and not (meaningful_quote_words & (claim_words | equivalents)):
        raise DraftingFailure("claim_not_lexically_grounded")
    if claim_words - allowed_claim_words:
        raise DraftingFailure("claim_contains_unsupported_terms")
    negation = re.compile(r"\b(?:לא|אין|בלי|אינו|אינה|אינם|אינן)\b")
    if len(quote_texts) == 1 and bool(negation.search(claim.text)) != bool(
        negation.search(quote_texts[0])
    ):
        raise DraftingFailure("claim_negation_conflicts_with_source")


def validate_structured_draft(
    raw: dict[str, Any], drafting_input: DraftingInput
) -> ValidatedAIDraft:
    """Check the model's draft strictly, and reject it (raise DraftingFailure with a reason code) if
    anything is not supported.

    Checks include: the answer has the right shape; the text is 20-8000 characters and has Hebrew
    words; every claim points to facts and legal sources that really exist and are approved; every
    quote appears in its source; statute section numbers and other numbers in the text must come
    from the sources; allegations that the facts do not mention are rejected. If all checks pass, it
    returns the validated draft with its citations.
    """
    try:
        result = ModelDraftOutput.model_validate(raw)
    except ValidationError as exc:
        raise DraftingFailure("malformed_structured_output") from exc
    claim_body = "\n\n".join(claim.text.strip() for claim in result.claims)
    if result.body is None:
        body = claim_body
    else:
        body = result.body.strip()
        if " ".join(body.split()) not in {
            " ".join(claim_body.split()),
            " ".join(" ".join(claim.text.strip() for claim in result.claims).split()),
        }:
            raise DraftingFailure("body_claim_mismatch")
    if len(body) < 20 or len(body) > 8000 or len(_HEBREW_WORDS.findall(body)) < 3:
        raise DraftingFailure("invalid_body")
    facts_used = {fact_id for claim in result.claims for fact_id in claim.supporting_fact_ids}
    sources_used = {
        source_id for claim in result.claims for source_id in claim.supporting_source_ids
    }
    if (
        set(result.supporting_fact_ids) != facts_used
        or set(result.legal_source_ids) != sources_used
    ):
        raise DraftingFailure("supporting_identifier_mismatch")
    if facts_used - drafting_input.facts.keys():
        raise DraftingFailure("unknown_fact_identifier")
    if sources_used - drafting_input.legal_sources.keys():
        raise DraftingFailure("unknown_or_unapproved_source_identifier")
    statutory_sections = set(_SECTION_CITATION.findall(body))
    if statutory_sections:
        allowed_sections = {
            str(drafting_input.legal_sources[source_id]["section"])
            for source_id in sources_used
            if drafting_input.legal_sources[source_id].get("section")
        }
        if not sources_used or not statutory_sections <= allowed_sections:
            raise DraftingFailure("unsupported_statutory_citation")
    for claim in result.claims:
        if set(claim.supporting_fact_ids) - drafting_input.facts.keys():
            raise DraftingFailure("unknown_fact_identifier")
        if set(claim.supporting_source_ids) - drafting_input.legal_sources.keys():
            raise DraftingFailure("unknown_or_unapproved_source_identifier")
        fact_quotes = {quote.fact_id for quote in claim.source_quotes if quote.fact_id}
        legal_quotes = {quote.source_id for quote in claim.source_quotes if quote.source_id}
        if fact_quotes != set(claim.supporting_fact_ids) or legal_quotes != set(
            claim.supporting_source_ids
        ):
            raise DraftingFailure("source_quote_identifier_mismatch")
        _validate_claim_support(claim, drafting_input.facts, drafting_input.legal_sources)
    source_text = "\n".join(drafting_input.facts.values())
    source_numbers = set(re.findall(r"\d+", source_text))
    for source_id in sources_used:
        source_numbers.update(
            re.findall(r"\d+", str(drafting_input.legal_sources[source_id].get("section") or ""))
        )
    if set(re.findall(r"\d+", body)) - source_numbers:
        raise DraftingFailure("unsupported_numeric_claim")
    for kind, pattern in _UNSUPPORTED_ALLEGATION.items():
        if pattern.search(body) and not pattern.search(source_text):
            raise DraftingFailure(f"unsupported_allegation_{kind}")
    for text in (*result.missing_information, *result.conflicts, *result.warnings):
        if not text.strip() or len(text) > 300:
            raise DraftingFailure("invalid_review_note")
    paraphrased = bool(
        drafting_input.original_user_narrative
        and drafting_input.original_user_narrative not in body
    )
    citations = []
    for record_id in sorted(sources_used):
        quote = next(
            source_quote.quote
            for claim in result.claims
            for source_quote in claim.source_quotes
            if source_quote.source_id == record_id
        )
        citations.append(
            {
                "id": record_id,
                "title": record_id,
                "source": str(drafting_input.legal_sources[record_id]["url"]),
                "quote": quote,
            }
        )
    return ValidatedAIDraft(
        body=body,
        claims=[claim.model_dump(mode="json") for claim in result.claims],
        supporting_fact_ids=sorted(facts_used),
        legal_source_ids=sorted(sources_used),
        missing_information=result.missing_information,
        conflicts=result.conflicts,
        warnings=result.warnings,
        requires_user_confirmation=result.requires_user_confirmation or paraphrased,
        citations=citations,
    )


def _invoke_bedrock(prompt: str, model_id: str | None = None) -> dict[str, Any]:
    """Ask the Bedrock model for a structured draft through a required tool call. Within the budget
    guard: the input tokens are counted, the maximum cost is reserved, the model is called once
    without retry, and the actual usage is recorded.
    """
    import boto3
    from botocore.config import Config

    client = boto3.Session().client(
        "bedrock-runtime",
        region_name=settings.AWS_REGION,
        config=Config(
            connect_timeout=5,
            read_timeout=BEDROCK_SDK_READ_TIMEOUT_SECONDS,
            retries={"total_max_attempts": 1, "mode": "standard"},
        ),
    )
    system = [{"text": LEGAL_SYSTEM_PROMPT}]
    messages = [{"role": "user", "content": [{"text": prompt}]}]
    tool_config = {
        "tools": [
            {
                "toolSpec": {
                    "name": "submit_grounded_appeal_draft",
                    "description": "Return the structured Hebrew appeal and grounding metadata.",
                    "inputSchema": {"json": ModelDraftOutput.model_json_schema()},
                }
            }
        ],
        "toolChoice": {"tool": {"name": "submit_grounded_appeal_draft"}},
    }
    model_id = model_id or settings.APPEALS_DRAFTING_MODEL or settings.BEDROCK_MODEL
    bedrock_budget.assert_enabled(settings=settings, model_id=model_id)
    stage_started = time.perf_counter()
    input_tokens = count_mantle_tokens(
        region=settings.AWS_REGION,
        model_id=model_id,
        system=system,
        messages=messages,
        tool_config=tool_config,
    )
    logger.info(
        "appeals_bedrock_stage stage=token_count model=%s input_tokens=%d latency_ms=%d",
        model_id,
        input_tokens,
        round((time.perf_counter() - stage_started) * 1000),
    )
    reservation = bedrock_budget.reserve(
        input_tokens=input_tokens + max(64, input_tokens // 10),
        settings=settings,
        max_output_tokens=settings.APPEALS_BEDROCK_MAX_OUTPUT_TOKENS,
        model_id=model_id,
    )
    logger.info(
        "appeals_bedrock_stage stage=reserved model=%s input_tokens=%d max_output_tokens=%d reserved_cost_usd=%.6f",
        model_id,
        input_tokens,
        settings.APPEALS_BEDROCK_MAX_OUTPUT_TOKENS,
        reservation.cost_usd,
    )
    request_started = time.perf_counter()
    response = client.converse(
        modelId=model_id,
        system=system,
        messages=messages,
        inferenceConfig={"maxTokens": settings.APPEALS_BEDROCK_MAX_OUTPUT_TOKENS},
        additionalModelRequestFields={"thinking": {"type": "disabled"}},
        toolConfig=tool_config,
    )
    usage = response.get("usage") or {}
    stop_reason = response.get("stopReason")
    content = (response.get("output") or {}).get("message", {}).get("content", [])
    block_types = [str(block.get("type") or next(iter(block), "unknown")) for block in content]
    tool_names = [
        str(block.get("toolUse", {}).get("name")) for block in content if "toolUse" in block
    ]
    request_id = (response.get("ResponseMetadata") or {}).get("RequestId")
    logger.info(
        "appeals_bedrock_stage stage=response model=%s request_id=%s latency_ms=%d stop_reason=%s block_types=%s tool_names=%s input_tokens=%s output_tokens=%s",
        model_id,
        request_id or "missing",
        round((time.perf_counter() - request_started) * 1000),
        stop_reason or "missing",
        ",".join(block_types) or "none",
        ",".join(tool_names) or "none",
        usage.get("inputTokens"),
        usage.get("outputTokens"),
    )
    reconciliation_started = time.perf_counter()
    bedrock_budget.reconcile(
        reservation,
        settings=settings,
        input_tokens=usage.get("inputTokens"),
        output_tokens=usage.get("outputTokens"),
    )
    logger.info(
        "appeals_bedrock_stage stage=reconciled model=%s request_id=%s latency_ms=%d input_tokens=%s output_tokens=%s",
        model_id,
        request_id or "missing",
        round((time.perf_counter() - reconciliation_started) * 1000),
        usage.get("inputTokens"),
        usage.get("outputTokens"),
    )
    if stop_reason == "max_tokens":
        raise DraftingFailure("truncated_structured_output")
    return response


async def build_ai_draft(
    fields: dict[str, Any],
    ground: str,
    user_facts: str,
    answers: dict[str, Any],
    today: date,
    evidence_descriptions: list[str] | None = None,
    revision_action: str | None = None,
    current_body: str | None = None,
) -> ValidatedAIDraft:
    """Ask the AI model (Claude on Bedrock) to write the appeal, and validate the answer.

    It needs the Bedrock drafting setting to be on. It builds the drafting input and a prompt (the
    facts, the grounds, the user's story, the approved legal sources and the required output
    format), calls the model within a time limit, and checks the answer with
    `validate_structured_draft`. With `revision_action` it rewrites an existing draft instead. If
    the call or validation fails it raises an error. It never quietly replaces the AI draft with a
    template.
    """
    if not settings.APPEALS_BEDROCK_DRAFTING_ENABLED:
        raise RuntimeError("Bedrock drafting is disabled")
    if settings.APPEALS_DRAFTING_PROVIDER != "bedrock":
        raise RuntimeError("Bedrock drafting provider is not configured")
    drafting_input = build_drafting_input(
        fields, ground, user_facts, answers, today, evidence_descriptions
    )
    if revision_action is not None and revision_action not in REVISION_INSTRUCTIONS:
        raise DraftingFailure("invalid_revision_action")
    from services.appeals_service.services.classification import classify_ticket

    classification = classify_ticket(
        authority=drafting_input.facts.get("ticket.authority"),
        violation_reason=drafting_input.facts.get("ticket.violation_reason"),
    )
    prompt = json.dumps(
        {
            "prompt_version": LEGAL_PROMPT_VERSION,
            "notice_classification": classification.kind.value,
            "procedure_status": "unverified",
            "confirmed_ticket_facts": drafting_input.facts,
            "selected_grounds": drafting_input.grounds,
            "original_user_narrative": drafting_input.original_user_narrative,
            "questionnaire_answers": drafting_input.questionnaire_answers,
            "confirmed_evidence_descriptions": drafting_input.evidence_descriptions,
            "approved_legal_sources": drafting_input.legal_sources,
            "revision_instruction": REVISION_INSTRUCTIONS[revision_action]
            if revision_action
            else None,
            "current_draft_for_style_only": _redact_identity_values(current_body or "")
            if revision_action
            else None,
            "output_contract": ModelDraftOutput.model_json_schema(),
        },
        ensure_ascii=False,
    )
    call_started = time.perf_counter()
    selected_model = (
        settings.APPEALS_REVISION_MODEL or settings.APPEALS_DRAFTING_MODEL or settings.BEDROCK_MODEL
        if revision_action
        else settings.APPEALS_DRAFTING_MODEL or settings.BEDROCK_MODEL
    )
    try:
        invocation = (
            asyncio.to_thread(_invoke_bedrock, prompt, selected_model)
            if revision_action and settings.APPEALS_REVISION_MODEL
            else asyncio.to_thread(_invoke_bedrock, prompt)
        )
        response = await asyncio.wait_for(invocation, timeout=BEDROCK_DRAFT_TIMEOUT_SECONDS)
    except TimeoutError as exc:
        logger.warning(
            "appeals_bedrock_stage stage=invoke_failed model=%s exception_type=%s latency_ms=%d",
            selected_model,
            type(exc).__name__,
            round((time.perf_counter() - call_started) * 1000),
        )
        raise DraftingFailure("provider_timeout") from exc
    except BedrockBudgetExceeded as exc:
        logger.warning(
            "appeals_bedrock_stage stage=invoke_failed model=%s exception_type=%s code=%s latency_ms=%d",
            selected_model,
            type(exc).__name__,
            exc.args[0] if exc.args else "unknown",
            round((time.perf_counter() - call_started) * 1000),
        )
        raise DraftingFailure(str(exc)) from exc
    except Exception as exc:
        logger.warning(
            "appeals_bedrock_stage stage=invoke_failed model=%s exception_type=%s latency_ms=%d",
            selected_model,
            type(exc).__name__,
            round((time.perf_counter() - call_started) * 1000),
        )
        raise DraftingFailure("provider_failure") from exc
    content = response.get("output", {}).get("message", {}).get("content", [])
    tool_inputs = [block.get("toolUse", {}).get("input") for block in content if "toolUse" in block]
    logger.info(
        "appeals_bedrock_stage stage=parsing model=%s content_blocks=%d tool_inputs=%d",
        selected_model,
        len(content),
        len(tool_inputs),
    )
    if len(tool_inputs) != 1 or not isinstance(tool_inputs[0], dict):
        raise DraftingFailure("malformed_provider_response")
    validated = validate_structured_draft(tool_inputs[0], drafting_input)
    logger.info(
        "appeals_bedrock_stage stage=validated model=%s claims=%d legal_sources=%d",
        selected_model,
        len(validated.claims),
        len(validated.legal_source_ids),
    )
    usage = response.get("usage") or {}
    input_tokens = usage.get("inputTokens")
    output_tokens = usage.get("outputTokens")
    estimated_cost = None
    if isinstance(input_tokens, int) and isinstance(output_tokens, int):
        estimated_cost = (
            input_tokens * settings.APPEALS_BEDROCK_INPUT_PRICE_PER_MILLION
            + output_tokens * settings.APPEALS_BEDROCK_OUTPUT_PRICE_PER_MILLION
        ) / 1_000_000
    latency_ms = round((time.perf_counter() - call_started) * 1000)
    return ValidatedAIDraft(
        **{
            **validated.__dict__,
            "input_tokens": input_tokens if isinstance(input_tokens, int) else None,
            "output_tokens": output_tokens if isinstance(output_tokens, int) else None,
            "estimated_cost_usd": estimated_cost,
            "latency_ms": latency_ms,
            "model_id": selected_model,
        }
    )


def unfilled_placeholders(body: str) -> list[str]:
    """The placeholders in a draft text that the user has not filled in yet."""
    return [m.group(0) for m in PLACEHOLDER.finditer(body)]
