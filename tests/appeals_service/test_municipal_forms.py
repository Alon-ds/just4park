from concurrent.futures import ThreadPoolExecutor

import pytest

from scripts.municipal_forms import PARKING, SCOOTER, EntrySession


def package(adapter):
    return dict(
        target="municipal" if adapter == SCOOTER else "authority",
        category=adapter.category,
        authority="tel_aviv",
        adapter=adapter.name,
        filing_category="cancel_or_object",
        start_url=adapter.start,
        notice_id_confirmed=True,
        fields=[
            {"key": k, "value": v}
            for k, v in {
                "ticket_number": "0012345678",
                "phone": "0500000000",
                "id_number": "000000018",
                "letter": "שלום\n\nבדיקה",
            }.items()
        ],
    )


@pytest.mark.parametrize(
    "patch",
    [
        {"authority": "other"},
        {"category": "unknown"},
        {"start_url": SCOOTER.start},
        {"adapter": "unknown"},
    ],
)
def test_unknown_route(patch):
    with pytest.raises(ValueError):
        EntrySession({**package(PARKING), **patch})


def browser_check():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(
                content_type="text/html", body="<form onsubmit='throw Error()'></form>"
            ),
        )
        page.goto(SCOOTER.entry)
        entry = EntrySession(package(SCOOTER))
        assert entry.inspect(page) == "selector_unverified"
        page.set_content("""<form><div><label for=cntBody_rdbRequestType1>בקשה לביטול דוח</label><input id=cntBody_rdbRequestType1 type=radio value=1></div>
        <input type=text id=cntBody_txtReportId><input type=text id=cntBody_txtIdNumber>
        <input id=captchaUserText><button>שלח</button></form>""")
        assert entry.inspect(page) == "authentication_required"
        assert entry.filled == ["filing_category", "ticket_number", "id_number"]
        assert page.input_value("#cntBody_txtReportId") == "0012345678"
        assert not page.input_value("#captchaUserText")
        page.fill("#cntBody_txtReportId", "999")
        assert entry.inspect(page) == "conflicting_ticket_number"
        assert page.input_value("#cntBody_txtReportId") == "999"
        page.goto(PARKING.entry)
        page.set_content("""<h1>בקשה לביטול דוח או השגה על החלטה להטיל קנס</h1>
        <select id=dropdownidType><option>תעודת זהות</option></select><input id=idNumberControl type=text>
        <select id=dropdowncontactType><option>טלפון נייד</option></select><input id=contactValueControl type=tel>""")
        entry = EntrySession(package(PARKING))
        assert entry.inspect(page) == "authentication_required"
        assert entry.filled == ["id_number", "phone"]
        page.set_content('<textarea id="mock"></textarea><input type=file><button>שלח</button>')
        assert entry.inspect(page) == "selector_unverified"
        assert page.input_value("#mock") == ""
        # Exercise a synthetic explicit mapping in isolation, never register it live.
        entry = EntrySession(package(PARKING))
        entry.put(page, "letter", "#mock", ".+([\\s\\S]*)")
        assert page.input_value("#mock") == "שלום\n\nבדיקה"
        page.set_content("<textarea id=mock maxlength=2></textarea>")
        entry = EntrySession(package(PARKING))
        entry.put(page, "letter", "#mock", "[\\s\\S]+")
        assert entry.error == "text_limit:2" and not page.input_value("#mock")
        browser.close()


def test_verified_controls():
    pytest.importorskip("playwright.sync_api")
    with ThreadPoolExecutor(1) as pool:
        pool.submit(browser_check).result(timeout=45)
