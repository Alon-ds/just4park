"""Runs the local autofill script's fill logic against the demo form in a real (headless)
Chromium. Skipped when Playwright or its browser is not installed."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from scripts import appeal_autofill
from services.appeals_service.services.autofill import build_package

DEMO_HTML = (
    Path(__file__).resolve().parents[2] / "services/appeals_service/static/demo_form.html"
).read_text(encoding="utf-8")

PKG = build_package(
    appeal_id="a1",
    target="demo",
    authority="tel_aviv",
    fields={"ticket_number": {"value": "12345678"}, "vehicle_plate": {"value": "1234567"}},
    letter="\u05dc\u05db\u05d1\u05d5\u05d3 \u05d4\u05ea\u05d5\u05d1\u05e2 \u05d4\u05e2\u05d9\u05e8\u05d5\u05e0\u05d9, \u05e0\u05d5\u05e1\u05d7 \u05d4\u05d1\u05e7\u05e9\u05d4.",
    text_hash="0" * 64,
    full_name="\u05d9\u05e9\u05e8\u05d0\u05dc \u05d9\u05e9\u05e8\u05d0\u05dc\u05d9",
    id_number="000000018",
)


def test_package_refuses_non_https(tmp_path: Path) -> None:
    bad = tmp_path / "p.json"
    bad.write_text(json.dumps({**PKG, "start_url": "http://evil.example"}), encoding="utf-8")
    with pytest.raises(SystemExit):
        appeal_autofill.load_package(bad)
    good = tmp_path / "g.json"
    good.write_text(json.dumps(PKG), encoding="utf-8")
    assert appeal_autofill.load_package(good)["never_submit"] is True


def test_package_refuses_authority_target_without_local_enablement(tmp_path: Path) -> None:
    authority_package = {
        **PKG,
        "is_demo": False,
        "start_url": "https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        "automation_authorized": True,
    }
    package_path = tmp_path / "authority.json"
    package_path.write_text(json.dumps(authority_package), encoding="utf-8")
    with pytest.raises(SystemExit, match="disabled or lacks authorization"):
        appeal_autofill.load_package(package_path)


def _browser_check() -> None:
    from playwright.sync_api import sync_playwright

    exe = os.environ.get("PW_CHROMIUM") or (
        "/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else None
    )
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        except Exception as exc:  # noqa: BLE001
            raise _NoBrowser(str(exc)) from exc
        try:
            page = browser.new_page()
            page.set_content(DEMO_HTML)
            page.evaluate(f"({appeal_autofill.PANEL_JS})({json.dumps(PKG, ensure_ascii=False)})")
            filled = appeal_autofill.fill_page(page, PKG["fields"])
            assert set(filled) == {
                "ticket_number",
                "vehicle_plate",
                "id_number",
                "full_name",
                "letter",
            }
            assert page.input_value("#ticket") == "12345678"
            assert page.input_value("#tz") == "000000018"
            assert (
                page.input_value("#reason")
                == "\u05dc\u05db\u05d1\u05d5\u05d3 \u05d4\u05ea\u05d5\u05d1\u05e2 \u05d4\u05e2\u05d9\u05e8\u05d5\u05e0\u05d9, \u05e0\u05d5\u05e1\u05d7 \u05d4\u05d1\u05e7\u05e9\u05d4."
            )
            assert page.is_checked("#decl") is False  # the declaration stays for the user
            assert page.is_visible("#f") and page.is_hidden("#done")  # nothing was submitted
            assert page.locator("#j4p-autofill-panel").count() == 1
            # A second pass leaves values the user may have edited alone.
            page.fill("#name", "\u05e9\u05dd \u05d0\u05d7\u05e8")
            verified = appeal_autofill.fill_page(page, PKG["fields"])
            assert "full_name" not in verified
            assert page.input_value("#name") == "\u05e9\u05dd \u05d0\u05d7\u05e8"
        finally:
            browser.close()


class _NoBrowser(Exception):
    pass


def test_fills_fields_but_never_submits_or_ticks() -> None:
    pytest.importorskip("playwright.sync_api")
    # Playwright's sync API runs its own event loop, so keep it off the test loop's thread.
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            pool.submit(_browser_check).result(timeout=60)
        except _NoBrowser as exc:
            pytest.skip(f"no browser: {exc}")


@pytest.mark.parametrize(
    "url,demo,expected",
    [
        ("https://www.tel-aviv.gov.il/form", False, True),
        ("https://www.tel-aviv.gov.il.evil.example/form", False, False),
        ("https://evil.example/form", False, False),
        ("https://www.tel-aviv.gov.il:444/form", False, False),
        ("http://localhost:8005/form", True, True),
        ("http://127.0.0.1:8005/form", True, True),
        ("http://localhost:8005/form", False, False),
    ],
)
def test_allowed_autofill_origin(url: str, demo: bool, expected: bool) -> None:
    assert appeal_autofill.allowed_url(url, demo=demo) is expected


def test_authority_automation_requires_flag_verified_fields_and_authorization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from services.appeals_service.services import autofill
    from services.shared.config import settings

    assert autofill.authority_target_available("tel_aviv") is False
    monkeypatch.setattr(settings, "MUNICIPALITY_AUTOMATION_ENABLED", True)
    assert autofill.authority_target_available("tel_aviv") is False
    profile = replace(
        autofill.PROFILES["tel_aviv"],
        verified_fields=True,
        authorization_status="authorized",
    )
    monkeypatch.setitem(autofill.PROFILES, "tel_aviv", profile)
    assert autofill.authority_target_available("tel_aviv") is True
