"""Checks that optional integration test reports cannot silently pass on skips."""

from pathlib import Path

import pytest

from scripts.ci.ci_verify_junit import verify_report


def _write(tmp_path: Path, body: str) -> Path:
    report = tmp_path / "report.xml"
    report.write_text(body, encoding="utf-8")
    return report


def test_requires_expected_number_of_cases(tmp_path: Path) -> None:
    path = _write(tmp_path, '<testsuite><testcase name="a"/></testsuite>')
    with pytest.raises(ValueError, match="Expected at least 2"):
        verify_report(path, 2)
    assert verify_report(path, 1) == 1


@pytest.mark.parametrize("tag", ["skipped", "failure", "error"])
def test_rejects_unexecuted_or_failed_cases(tmp_path: Path, tag: str) -> None:
    report = _write(tmp_path, f'<testsuite><testcase name="case"><{tag}/></testcase></testsuite>')
    with pytest.raises(ValueError, match="not fully executed"):
        verify_report(report, 1)


def test_accepts_multiple_suites_with_all_cases_executed(tmp_path: Path) -> None:
    xml = (
        "<testsuites>"
        '<testsuite><testcase name="first"/></testsuite>'
        '<testsuite><testcase name="second"/></testsuite>'
        "</testsuites>"
    )
    assert verify_report(_write(tmp_path, xml), 2) == 2


def test_only_named_skips_can_be_deferred(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        '<testsuite><testcase classname="suite" name="live"><skipped/></testcase>'
        '<testcase classname="suite" name="unit"/></testsuite>',
    )
    assert verify_report(report, 2, allowed_skips=frozenset({"suite::live"})) == 1
    with pytest.raises(ValueError, match="suite::live: skipped"):
        verify_report(report, 2)


def test_allowlist_cannot_hide_missing_or_failed_cases(tmp_path: Path) -> None:
    report = _write(tmp_path, '<testsuite><testcase name="unit"/></testsuite>')
    with pytest.raises(ValueError, match="expected integration case missing"):
        verify_report(report, 1, allowed_skips=frozenset({"suite::live"}))
    xml = '<testsuite><testcase classname="suite" name="live"><failure/></testcase></testsuite>'
    report = _write(tmp_path, xml)
    with pytest.raises(ValueError, match="suite::live: failure"):
        verify_report(report, 1, allowed_skips=frozenset({"suite::live"}))


def test_rejects_duplicate_case_ids(tmp_path: Path) -> None:
    xml = '<testsuite><testcase name="same"/><testcase name="same"/></testsuite>'
    report = _write(tmp_path, xml)
    with pytest.raises(ValueError, match="duplicate testcase"):
        verify_report(report, 2)
