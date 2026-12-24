"""Voice interpretation: schema validation and the safety guard, with a fake model (no AWS)."""

import json

import pytest

from services.ai_service.voice.interpret import (
    InterpretContext,
    VoiceInterpretation,
    contains_blocked_action,
    interpret_transcript,
)
from services.ai_service.voice.places_client import PlaceCandidate
from services.ai_service.voice.resolve import ResolveConfig, resolve_destination


class FakeModel:
    """Returns a canned reply and records whether it was called."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls = 0

    async def complete(self, transcript: str, context: InterpretContext) -> str:
        self.calls += 1
        return self.reply


def _reply(**fields: object) -> str:
    base: dict[str, object] = {"intent": "search_parking", "confidence": "high"}
    base.update(fields)
    return json.dumps(base, ensure_ascii=False)


# (transcript, model reply, expected intent, expected needs_confirmation)
ALLOWED = [
    ("תמצא לי חניה ליד הבימה", _reply(destination_text="הבימה"), "search_parking", False),
    (
        "find parking near Dizengoff Center",
        _reply(destination_text="Dizengoff Center"),
        "search_parking",
        False,
    ),
    (
        "חניה זולה ליד שרונה",
        _reply(destination_text="שרונה", max_price_per_hour=15),
        "search_parking",
        False,
    ),
    (
        "חניה מקורה באזור הנמל",
        _reply(destination_text="הנמל", filters=["covered"]),
        "search_parking",
        False,
    ),
    (
        "חניה ל-3 שעות ליד הקריה",
        _reply(destination_text="הקריה", duration_minutes=180),
        "search_parking",
        False,
    ),
    (
        "חניה לטעינת רכב חשמלי ליד עזריאלי",
        _reply(destination_text="עזריאלי", filters=["ev"]),
        "search_parking",
        False,
    ),
    (
        "חניה נגישה ליד איכילוב",
        _reply(destination_text="איכילוב", filters=["accessible"]),
        "search_parking",
        False,
    ),
    ("יותר זול", _reply(intent="refine_search", follow_up="cheaper"), "refine_search", False),
    ("קרוב יותר", _reply(intent="refine_search", follow_up="closer"), "refine_search", False),
    ("הבא", _reply(intent="select_result", follow_up="next"), "select_result", False),
    ("הקודם", _reply(intent="select_result", follow_up="previous"), "select_result", False),
    (
        "בחר את הראשון",
        _reply(intent="select_result", follow_up="select_first"),
        "select_result",
        False,
    ),
    ("תקריא לי את התוצאות", _reply(intent="read_results"), "read_results", False),
    ("תחזור על זה", _reply(intent="read_results", follow_up="repeat"), "read_results", False),
    ("פתח ניווט", _reply(intent="navigate"), "navigate", False),
    (
        "חניה ליד איפשהו",
        _reply(destination_text="איפשהו", confidence="low"),
        "search_parking",
        True,
    ),
    ("חניה", _reply(confidence="medium"), "search_parking", True),
    (
        "park near the beach",
        _reply(destination_text="the beach", confidence="medium"),
        "search_parking",
        True,
    ),
]

# Anything that books, pays, cancels or appeals must be refused WITHOUT calling the model.
BLOCKED = [
    "תזמין לי חניה ליד הבימה",
    "הזמן את החניון הזה",
    "תשלם על החניה",
    "בטל את ההזמנה",
    "אני רוצה לערער על דוח",
    "book a spot near the market",
    "pay for parking",
    "cancel my reservation",
    "please refund me",
    "file an appeal",
    "delete my account",
    "תמצא חניה ליד הבימה ותזמין אותה",
]


@pytest.mark.parametrize(("transcript", "reply", "intent", "needs_confirmation"), ALLOWED)
async def test_allowed_sentences_map_to_validated_intents(
    transcript: str, reply: str, intent: str, needs_confirmation: bool
) -> None:
    model = FakeModel(reply)
    result = await interpret_transcript(transcript, InterpretContext(), model)
    assert result.intent == intent
    assert result.needs_confirmation is needs_confirmation
    assert model.calls == 1


@pytest.mark.parametrize("transcript", BLOCKED)
async def test_blocked_requests_never_reach_the_model(transcript: str) -> None:
    model = FakeModel(_reply(destination_text="x"))
    result = await interpret_transcript(transcript, InterpretContext(), model)
    assert result.intent == "unsupported"
    assert result.reason == "blocked_action"
    assert model.calls == 0


async def test_model_cannot_smuggle_a_blocked_intent() -> None:
    model = FakeModel(_reply(intent="book", destination_text="הבימה"))
    result = await interpret_transcript("חניה ליד הבימה", InterpretContext(), model)
    assert result.intent == "unsupported"
    assert result.reason == "invalid_model_output"


@pytest.mark.parametrize(
    "reply",
    [
        "not json at all",
        "[]",
        _reply(extra_field="x"),
        _reply(duration_minutes=-5),
        _reply(duration_minutes=100000),
        _reply(max_price_per_hour=-1),
        _reply(filters=["nuclear"]),
        _reply(destination_text="x" * 500),
        _reply(follow_up="pay_now"),
    ],
)
async def test_invalid_model_output_is_rejected(reply: str) -> None:
    result = await interpret_transcript("חניה ליד הבימה", InterpretContext(), FakeModel(reply))
    assert result.intent == "unsupported"
    assert result.reason == "invalid_model_output"


async def test_json_inside_a_markdown_fence_is_accepted() -> None:
    reply = "```json\n" + _reply(destination_text="הבימה") + "\n```"
    result = await interpret_transcript("חניה ליד הבימה", InterpretContext(), FakeModel(reply))
    assert result.intent == "search_parking"
    assert result.destination_text == "הבימה"


async def test_model_failure_degrades_to_unsupported() -> None:
    class Boom:
        async def complete(self, transcript: str, context: InterpretContext) -> str:
            raise RuntimeError("bedrock down")

    result = await interpret_transcript("חניה ליד הבימה", InterpretContext(), Boom())
    assert result.intent == "unsupported"
    assert result.reason == "model_unavailable"


async def test_model_failure_logs_only_stage_and_error_class(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Boom:
        async def complete(self, transcript: str, context: InterpretContext) -> str:
            raise RuntimeError("secret provider message")

    with caplog.at_level("WARNING"):
        await interpret_transcript("חניה ליד הבימה", InterpretContext(), Boom())
    record = next(
        r for r in caplog.records if r.getMessage() == "voice interpretation model call failed"
    )
    assert record.stage == "model"  # type: ignore[attr-defined]
    assert record.error_type == "RuntimeError"  # type: ignore[attr-defined]
    assert "secret provider message" not in caplog.text
    assert "הבימה" not in caplog.text


async def test_empty_transcript_is_unsupported_without_model_call() -> None:
    model = FakeModel(_reply())
    result = await interpret_transcript("   ", InterpretContext(), model)
    assert result.intent == "unsupported"
    assert result.reason == "empty_transcript"
    assert model.calls == 0


def test_search_without_destination_needs_confirmation() -> None:
    parsed = VoiceInterpretation.model_validate({"intent": "search_parking", "confidence": "high"})
    assert parsed.needs_confirmation is True


BLOCKED_HEBREW_FORMS = [
    "תערער על הדוח",
    "תערערי על הדוח",
    "ערער על הדוח",
    "ערערי על הדוח",
    "אני רוצה לערער על הדוח",
    "אני אערער על הדוח",
    "נערער על הדוח",
    "ערערתי על הדוח",
    "הגש ערעור על הדוח",
    "תזמין לי חניה",
    "תזמיני לי חניה",
    "הזמן חניה ליד הבימה",
    "הזמיני חניה ליד הבימה",
    "הזמנתי חניה",
    "אני רוצה להזמין חניה",
    "אזמין חניה ליד הבימה",
    "נזמין חניה",
    "הוא יזמין חניה",
    "הזמנה של חניה בשרונה",
    "תבטל את החניה",
    "תבטלי את החניה",
    "בטל את ההזמנה",
    "בטלי את ההזמנה",
    "אבטל את החניה",
    "נבטל את החניה",
    "רוצה לבטל חניה",
    "ביטול של החניה",
    "ביטלתי את החניה",
    "תשלם על החניה",
    "תשלמי על החניה",
    "שלם על החניה",
    "שלמי על החניה",
    "נשלם על החניה",
    "אשלם על החניה",
    "לשלם על החניה",
    "שילמתי על החניה",
    "תשלום עבור החניה",
    "אני רוצה החזר כספי",
    "תן לי החזר",
    "אני רוצה זיכוי",
    "תמחק את החשבון",
    "תמחקי את החשבון",
    "מחק את החשבון",
    "מחקי את החשבון",
    "אמחק את החשבון",
    "נמחק את החשבון",
    "למחוק את החשבון",
    "מחיקה של החשבון",
    "חניה ותשלם על זה",
    "חניה ולבטל",
    "בטלו את ההזמנה",
    "שלמו על החניה",
    "ערערו על הדוח",
    "מחקו את החשבון",
    "הזמינו חניה",
    "תבטלו את החניה",
    "תשלמו על החניה",
    "תערערו על הדוח",
    "תמחקו את החשבון",
    "תזמינו חניה",
    "ביטולים של חניה",
    "תשלומים על חניה",
    "הזמנות של חניה",
    "ערעורים על דוחות",
    "תחזיר לי את הכסף",
    "אני רוצה להחזיר את החניה",
    "תחזירי לי את הכסף",
    "תחזירו לי את הכסף",
    "נחזיר את החניה",
    "אחזיר את החניה",
    "הוא יחזיר את הכסף",
    "תחייב אותי",
    "תחייבי אותי",
    "אחייב אותך",
    "נחייב אותך",
    "לחייב את הכרטיס",
    "חיוב על החניה",
    "חיובים על החניה",
    "תְּבַטֵּל את החניה",
    "תערער' על הדוח",
    "ותשלם על זה",
    "ולבטל את זה",
    "ותזמין חניה",
    "בוק לי חניה",
    "תעשה book לחניה",
    "תעשה cancel",
]

INNOCENT_PARKING = [
    "חניה ליד התחנה המרכזית",
    "תמצא לי חניה בתל אביב",
    "חניה ברחוב בן יהודה",
    "חניה ליד תחנת הרכבת",
    "חניה בשרונה לשעתיים",
    "חניה זולה ליד הבימה",
    "חניה ליד תיאטרון הבימה",
    "תחפש חניה פרטית ליד עזריאלי",
    "חניה ברחוב המלך ג'ורג'",
    "Parking near Dizengoff Square",
    "תראה לי חניה ליד כיכר דיזנגוף",
    "תתחיל חיפוש חניה בתל השומר",
    "חניה ליד תחנת אוטובוס",
    "אני מחפש חניה ברחוב ירושלים",
    "נחפש חניה ליד הנמל",
    "יש חניה פנויה בנחלת בנימין",
    "אחפש חניה ליד תל אביב",
    "חניה מקורה ליד תערוכת הספרים",
    "תנווט לחניה הקרובה",
    "חניה לזמן קצר",
    "חניה לזמן מוגבל",
    "חניה ליד ימין",
    "חניה בנמל",
    "חניה באזור הנמל",
    "חניה באשדוד",
    "חניה ליד איכילוב",
    "חניה בישראל",
    "חניה ביפו",
    "חניה בנווה צדק",
    "חניה ברחוב אלנבי",
    "חזרה הביתה",
    "חניה בחיפה",
    "חניה ליד חיוג",
]


@pytest.mark.parametrize("transcript", BLOCKED_HEBREW_FORMS)
async def test_hebrew_action_forms_are_blocked_before_the_model(transcript: str) -> None:
    assert contains_blocked_action(transcript)
    model = FakeModel(_reply(destination_text="x"))
    result = await interpret_transcript(transcript, InterpretContext(), model)
    assert result.intent == "unsupported"
    assert result.reason == "blocked_action"
    assert model.calls == 0


@pytest.mark.parametrize("transcript", INNOCENT_PARKING)
def test_innocent_parking_sentences_are_not_blocked(transcript: str) -> None:
    assert not contains_blocked_action(transcript)


@pytest.mark.parametrize(
    ("transcript", "heard", "expected"),
    [
        ("חניה בחולון ליד עזריאלי", "עזריאלי", "עזריאלי חולון"),
        ("בגבעתיים, תמצא חניה ליד הרצל 5", "הרצל 5", "הרצל 5 גבעתיים"),
        ('ר"ג, חניה ליד הרצל 5', "הרצל 5", "הרצל 5 רמת גן"),
        ("parking in Holon near Azrieli", "Azrieli", "Azrieli חולון"),
        # The same street exists elsewhere, so Tel Aviv must not get lost either.
        ("חניה בתל אביב ליד הרצל 5", "הרצל 5", "הרצל 5 תל אביב"),
        # The street has the name of a city, and another city was said.
        ("ירושלים 5 בחולון", "ירושלים 5", "ירושלים 5 חולון"),
        # Nothing was lost.
        ("חניה ליד עזריאלי חולון", "עזריאלי חולון", "עזריאלי חולון"),
        ("חניה בקריית אונו ליד הרצל 5", "הרצל 5 קרית אונו", "הרצל 5 קרית אונו"),
        ("חניה ברמת גן ליד הרצל 5", "Herzl 5 Ramat Gan", "Herzl 5 Ramat Gan"),
        ("חניה ליד רחוב ירושלים", "רחוב ירושלים", "רחוב ירושלים"),
        ("חניה באזור עזריאלי", "עזריאלי", "עזריאלי"),
        # Where the driver is or comes from is not the destination.
        ("אני בחולון, תמצא חניה ליד עזריאלי", "עזריאלי", "עזריאלי"),
        ("אני נמצאת בחולון, תמצא חניה ליד עזריאלי", "עזריאלי", "עזריאלי"),
        ("אני נוסע מחולון לעזריאלי", "עזריאלי", "עזריאלי"),
    ],
)
@pytest.mark.parametrize("confidence", ["high", "low"])
async def test_city_that_the_model_left_out_is_put_back(transcript, heard, expected, confidence):
    model = FakeModel(_reply(destination_text=heard, confidence=confidence))
    result = await interpret_transcript(transcript, InterpretContext(), model)
    assert (result.destination_text, result.confidence) == (expected, confidence)


async def test_put_back_city_keeps_the_length_limit():
    model = FakeModel(_reply(destination_text="א" * 120))
    result = await interpret_transcript("חניה בחולון", InterpretContext(), model)
    assert len(result.destination_text) == 120
    assert result.destination_text.endswith(" חולון")


async def test_left_out_city_is_not_searched_silently_in_tel_aviv():
    """From the transcript to the resolver: Azrieli in Holon is not the landmark of Tel Aviv."""
    model = FakeModel(_reply(destination_text="עזריאלי", confidence="low"))
    heard = await interpret_transcript("חניה בחולון ליד עזריאלי", InterpretContext(), model)

    class TelAvivOnly:
        async def search(self, text, bias_lat, bias_lon, max_results=5):
            label = "מרכז עזריאלי, תל אביב - יפו, ישראל"
            return [PlaceCandidate("raw", label, "PointOfInterest", 32.0745, 34.7919)]

    result = await resolve_destination(
        heard.destination_text, TelAvivOnly(), ResolveConfig(500, 32.078, 34.774, 25_000)
    )
    assert (result.status, result.confirm_recommended) == ("resolved", True)
