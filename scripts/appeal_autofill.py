"""Open an appeal form in a visible browser on YOUR computer and fill it in. Never presses send.

Usage (on your own machine, not the server):

    pip install playwright && playwright install chromium
    python scripts/appeal_autofill.py appeal-<id>.json

The JSON file is the "autofill package" downloaded from the Just4Park appeals page after you
approve the letter. The script:

1. opens ``start_url`` in a normal, visible Chromium window;
2. on every page you reach, fills empty fields whose label matches (e.g. "\u05de\u05e1\u05e4\u05e8 \u05d3\u05d5\u05d7");
3. shows a side panel with every value and a copy button, for anything it could not fill;
4. never clicks a submit button, never ticks declaration boxes, and never sends anything itself.

You read the form, tick the declarations, and press "send" yourself. Then return to Just4Park and
enter the confirmation number the site showed you.
"""

import argparse
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

PANEL_JS = r"""
(pkg) => {
  if (window.top !== window || document.getElementById("j4p-autofill-panel")) return;
  const mount = () => {
    if (!document.body || document.getElementById("j4p-autofill-panel")) return;
    const box = document.createElement("aside");
    box.id = "j4p-autofill-panel";
    box.setAttribute("dir", "rtl");
    // A fixed column on the left; the page is pushed aside so the panel never covers the form.
    box.style.cssText = "position:fixed;top:0;left:0;bottom:0;z-index:2147483647;width:300px;" +
      "overflow:auto;background:#fff;color:#1d2330;border-right:2px solid #2b59c3;" +
      "padding:12px;font:14px/1.4 system-ui,Arial,sans-serif;box-sizing:border-box";
    const root = document.documentElement;
    const prevMargin = root.style.marginLeft;
    root.style.marginLeft = "310px";
    const h = document.createElement("div");
    h.style.cssText = "font-weight:700;margin-bottom:6px";
    h.textContent = "Just4Park: \u05de\u05d9\u05dc\u05d5\u05d9 \u05d0\u05d5\u05d8\u05d5\u05de\u05d8\u05d9";
    const warn = document.createElement("div");
    warn.style.cssText = "background:#fff4d6;border-radius:6px;padding:6px;margin-bottom:8px";
    warn.textContent = "\u05d4\u05de\u05e2\u05e8\u05db\u05ea \u05dc\u05d0 \u05dc\u05d5\u05d7\u05e6\u05ea \u05e2\u05dc \u05e9\u05dc\u05d9\u05d7\u05d4. \u05e7\u05e8\u05d0 \u05d0\u05ea \u05d4\u05d8\u05d5\u05e4\u05e1, \u05e1\u05de\u05df \u05d4\u05e6\u05d4\u05e8\u05d5\u05ea \u05d5\u05dc\u05d7\u05e5 \u05e9\u05dc\u05d9\u05d7\u05d4 \u05d1\u05e2\u05e6\u05de\u05da.";
    box.append(h, warn);
    if (pkg.note) {
      const n = document.createElement("div");
      n.style.cssText = "color:#5b6475;margin-bottom:8px";
      n.textContent = pkg.note;
      box.append(n);
    }
    for (const f of pkg.fields) {
      const row = document.createElement("div");
      row.style.cssText = "border-top:1px solid #e3e6eb;padding:6px 0";
      const t = document.createElement("div");
      t.style.cssText = "font-weight:600";
      t.textContent = f.title;
      const v = document.createElement("div");
      v.style.cssText = "white-space:pre-wrap;max-height:90px;overflow:auto;color:#333";
      v.textContent = f.value;
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = "\u05d4\u05e2\u05ea\u05e7";
      b.style.cssText = "margin-top:4px;padding:2px 10px;cursor:pointer";
      b.onclick = () => navigator.clipboard.writeText(f.value).then(() => {
        b.textContent = "\u05d4\u05d5\u05e2\u05ea\u05e7"; setTimeout(() => (b.textContent = "\u05d4\u05e2\u05ea\u05e7"), 1200);
      });
      row.append(t, v, b);
      box.append(row);
    }
    const close = document.createElement("button");
    close.type = "button";
    close.textContent = "\u05d4\u05e1\u05ea\u05e8 \u05d7\u05dc\u05d5\u05e0\u05d9\u05ea";
    close.style.cssText = "margin-top:8px;cursor:pointer";
    close.onclick = () => { box.remove(); root.style.marginLeft = prevMargin; };
    box.append(close);
    document.body.append(box);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
}
"""


def allowed_url(url: str, *, demo: bool) -> bool:
    """Restrict sensitive data to known origins."""
    try:
        parsed = urlsplit(url)
        if parsed.username or parsed.password:
            return False
        if demo:
            return parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
        return (
            parsed.scheme == "https"
            and parsed.hostname in {"www.tel-aviv.gov.il", "parking.tel-aviv.gov.il", "www5.tel-aviv.gov.il"}
            and parsed.port in (None, 443)
            and (parsed.hostname != "www5.tel-aviv.gov.il" or parsed.path.lower().startswith("/tlvformcollection/tlvagds/agdshrequest/"))
        )
    except ValueError:
        return False


def load_package(path: Path) -> dict[str, Any]:
    pkg = json.loads(path.read_text(encoding="utf-8"))
    if pkg.get("version") != 1 or not pkg.get("never_submit"):
        raise SystemExit("This file is not a Just4Park autofill package.")
    url = str(pkg.get("start_url", ""))
    if not allowed_url(url, demo=pkg.get("is_demo") is True):
        raise SystemExit("Refusing to open an unverified appeal origin.")
    return pkg


def fill_page(page: Any, fields: list[dict[str, Any]], *, demo: bool = True) -> list[str]:
    """Fill empty text inputs/textareas whose label matches. Returns the keys it filled.
    Only ``fill`` is ever called: no clicks, no checkboxes, no form submission."""
    filled: list[str] = []
    for frame in page.frames:
        if not (demo and frame.url == "about:blank") and not allowed_url(frame.url, demo=demo):
            continue
        for f in fields:
            if f["key"] in filled:
                continue
            for label in f["labels"]:
                loc = frame.get_by_label(re.compile(re.escape(label)))
                try:
                    if loc.count() != 1:
                        continue
                    target = loc.first
                    kind = (target.get_attribute("type") or "text").lower()
                    if kind in ("checkbox", "radio", "submit", "button", "file", "hidden"):
                        continue
                    if not (target.is_visible() and target.is_editable()):
                        continue
                    if target.input_value():
                        if target.input_value() == str(f["value"]):
                            filled.append(f["key"])
                        break
                    target.fill(str(f["value"]))
                    if target.input_value() == str(f["value"]):
                        filled.append(f["key"])
                    break
                except Exception:  # noqa: BLE001 - a field we cannot fill stays in the side panel
                    continue
    return filled


def fill_scooter_entry(page: Any, fields: list[dict[str, Any]]) -> list[str]:
    """Only the ticket field on the inspected municipal entry page is verified."""
    if page.url.split("?", 1)[0].lower() != "https://www5.tel-aviv.gov.il/tlvformcollection/tlvagds/agdshrequest/default.aspx":
        return []
    ticket = next((str(field["value"]) for field in fields if field["key"] == "ticket_number"), None)
    if not ticket:
        return []
    field = page.locator("#cntBody_txtReportId")
    if field.count() != 1 or not field.is_visible() or not field.is_editable() or field.input_value():
        return []
    field.fill(ticket)
    return ["ticket_number"] if field.input_value() == ticket else []


def run(
    pkg: dict[str, Any], headless: bool = False,
    progress: Callable[[str, list[str] | None], None] | None = None,
) -> None:
    from playwright.sync_api import sync_playwright

    demo = pkg.get("is_demo") is True
    if not allowed_url(pkg["start_url"], demo=demo):
        raise ValueError("Unverified appeal origin")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        if progress:
            progress("browser_opened", None)
        context = browser.new_context(locale="he-IL")

        def on_load(page: Any) -> None:
            if not allowed_url(page.url, demo=demo):
                return
            if pkg.get("adapter") == "municipal_scooter":
                done = fill_scooter_entry(page, pkg["fields"])
                if progress:
                    progress("authentication_required", done)
            elif demo or pkg.get("verified_fields"):
                if progress:
                    progress("fields_discovered", None)
                    progress("filling_in_progress", None)
                done = fill_page(page, pkg["fields"], demo=demo)
                if progress:
                    progress("ready_for_user_review" if done else "manual_completion_required", done)
            else:
                done = []
                if progress:
                    progress("authentication_required", done)
            page.evaluate(
                """(pkg) => {
                    if (["www.tel-aviv.gov.il", "parking.tel-aviv.gov.il"].includes(location.hostname) ||
                        (pkg.is_demo && ["localhost", "127.0.0.1"].includes(location.hostname))) {
                        return ("""
                + PANEL_JS
                + """)(pkg);
                    }
                }""",
                pkg,
            )
            print(f"Verified fields: {', '.join(done) or 'nothing (use the side panel)'}")

        def watch(page: Any) -> None:
            page.on("load", lambda: on_load(page))

        context.on("page", watch)
        page = context.new_page()
        page.goto(pkg["start_url"])
        print("The form is open. Read it, tick the declarations and press send yourself.")
        print("Close the browser window when you are done.")
        try:
            while context.pages:
                context.pages[0].wait_for_timeout(1000)
        except Exception:  # noqa: BLE001 - the user closed the window
            pass
        browser.close()
    print("If you pressed send, go back to Just4Park and enter the confirmation number.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("package", type=Path, help="autofill package JSON from Just4Park")
    args = parser.parse_args(argv)
    run(load_package(args.package))


if __name__ == "__main__":
    main()
