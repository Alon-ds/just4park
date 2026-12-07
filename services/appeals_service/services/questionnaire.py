"""APP-212: Dynamic questionnaire driven by classification and missing facts.

Questions adapt based on fine type, authority, procedure and already-known information.
Blocking questions must be answered before draft generation; optional questions improve quality."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from services.appeals_service.services.classification import (
    ClassificationResult,
    FineType,
    LegalNoticeType,
)
from services.appeals_service.services.procedure import MissingInfo, ProcedureSelection


@dataclass(frozen=True)
class DynamicQuestion:
    key: str
    text: str
    blocking: bool
    category: str  # "date" | "classification" | "procedure" | "evidence" | "facts"
    depends_on: str | None = None


def generate_questions(
    fields: dict[str, Any],
    classification: ClassificationResult | None,
    procedure: ProcedureSelection | None,
    ground: str | None,
    user_facts: str | None,
    answers: dict[str, Any],
) -> list[DynamicQuestion]:
    questions: list[DynamicQuestion] = []

    # --- Date questions ---
    if not _field_value(fields, "violation_date"):
        questions.append(
            DynamicQuestion(
                key="field:violation_date",
                text="מה תאריך העבירה המצוין בדוח?",
                blocking=True,
                category="date",
            )
        )

    if not _field_value(fields, "issue_date") and _field_value(fields, "violation_date"):
        # Issue date may differ from violation date
        questions.append(
            DynamicQuestion(
                key="field:issue_date",
                text=("מה תאריך הנפקת הדוח? אם זהה תאריך העבירה, אפשר לדלג."),
                blocking=False,
                category="date",
            )
        )

    receipt_needed = procedure and procedure.deadline.needs_receipt_date
    if receipt_needed and not answers.get("receipt_date"):
        questions.append(
            DynamicQuestion(
                key="receipt_date",
                text=("מתי קיבלת את ההודעה? המועד תלוי בתאריך הקבלה."),
                blocking=True,
                category="date",
            )
        )

    # --- Classification questions ---
    if not _field_value(fields, "authority"):
        questions.append(
            DynamicQuestion(
                key="field:authority",
                text=("מי הרשות שהנפיקה את הדוח? השם מופיע בדרך כלל בראש הדוח."),
                blocking=True,
                category="classification",
            )
        )
    elif classification and classification.needs_user_confirmation:
        questions.append(
            DynamicQuestion(
                key="confirm_authority",
                text=("האם הרשות המנפיקה נכונה?"),
                blocking=True,
                category="classification",
            )
        )

    if classification and classification.fine_type == FineType.UNKNOWN:
        questions.append(
            DynamicQuestion(
                key="fine_type",
                text=("מה סוג הדוח? למשל: חניה, קורקינט, אופניים חשמליים, נתיב תחבורה ציבורית."),
                blocking=True,
                category="classification",
            )
        )

    if classification and classification.legal_notice_type == LegalNoticeType.UNKNOWN:
        questions.append(
            DynamicQuestion(
                key="legal_notice_type",
                text=("איזה סוג הודעה מופיע על המסמך? למשל: דוח חניה, הודעה על קנס, קנס מותנה."),
                blocking=False,
                category="classification",
            )
        )

    # --- Procedure questions ---
    if procedure and procedure.unsupported_reason:
        # Don't ask procedure questions when the whole procedure is unsupported
        pass
    elif procedure and procedure.missing_info:
        for mi in procedure.missing_info:
            if mi.field_name not in {q.key.replace("field:", "") for q in questions}:
                questions.append(
                    DynamicQuestion(
                        key=f"procedure:{mi.field_name}",
                        text=mi.reason,
                        blocking=mi.blocking,
                        category="procedure",
                    )
                )

    # --- Facts and evidence questions ---
    if not _field_value(fields, "ticket_number"):
        questions.append(
            DynamicQuestion(
                key="field:ticket_number",
                text="מה מספר הדוח?",
                blocking=True,
                category="facts",
            )
        )

    if not ground:
        questions.append(
            DynamicQuestion(
                key="ground",
                text="מה קרה בפועל? מדוע לדעתך אין לך עילה לקבל את הדוח?",
                blocking=True,
                category="facts",
            )
        )
    elif not (user_facts or "").strip():
        questions.append(
            DynamicQuestion(
                key="facts",
                text="תאר את הנסיבות של האירוע.",
                blocking=True,
                category="facts",
            )
        )

    if not str(answers.get("evidence") or "").strip():
        questions.append(
            DynamicQuestion(
                key="evidence",
                text=("איזו ראיות תוכל לצרף? למשל: צילום, קבלה, אישור תשלום. אם אין, כתוב 'אין'."),
                blocking=False,
                category="evidence",
            )
        )

    # --- Objection-specific questions ---
    if answers.get("previous_objection") or _has_previous_objection(fields, answers):
        if not answers.get("objection_response_date"):
            questions.append(
                DynamicQuestion(
                    key="objection_response_date",
                    text="מתי קיבלת את התשובה להשגה?",
                    blocking=True,
                    category="procedure",
                    depends_on="previous_objection",
                )
            )

    return questions


def _field_value(fields: dict[str, Any], name: str) -> Any:
    return (fields.get(name) or {}).get("value")


def _has_previous_objection(fields: dict[str, Any], answers: dict[str, Any]) -> bool:
    return bool(answers.get("has_objected"))
