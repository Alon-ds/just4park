import json
from pathlib import Path

import httpx
import pytest

from scripts import voice_eval
from scripts.voice_eval import (
    Sample,
    char_error_rate,
    normalize,
    percentile,
    summarize,
    word_error_rate,
)

SARONA_SENTENCE = "תמצא לי חניה ליד שרונה"
SARONA_WRONG = "תמצא לי חניה ליד שרוני"


def test_normalize_drops_punctuation_case_and_vowel_marks() -> None:
    assert normalize("Find  Me, Parking!") == "find me parking"
    assert normalize("שָׁרוֹנָה") == "שרונה"


def test_word_error_rate() -> None:
    assert word_error_rate(SARONA_SENTENCE, SARONA_SENTENCE) == 0
    assert word_error_rate(SARONA_SENTENCE, SARONA_WRONG) == pytest.approx(1 / 5)
    assert word_error_rate("a b c d", "a b") == pytest.approx(0.5)
    assert word_error_rate("", "") == 0
    assert word_error_rate("", "x") == 1


def test_char_error_rate_is_finer_than_word_error_rate() -> None:
    assert (
        0
        < char_error_rate(SARONA_SENTENCE, SARONA_WRONG)
        < word_error_rate(SARONA_SENTENCE, SARONA_WRONG)
    )


def test_percentile() -> None:
    assert percentile([1, 2, 3, 4], 0.5) == 2
    assert percentile([1, 2, 3, 4], 0.95) == 4
    assert percentile([], 0.5) != percentile([], 0.5)  # NaN


def test_summarize_counts_failures_separately() -> None:
    samples = [
        Sample("a.webm", SARONA_SENTENCE, SARONA_SENTENCE, 1.0),
        Sample("b.webm", SARONA_SENTENCE, SARONA_WRONG, 3.0),
        Sample("c.webm", SARONA_SENTENCE, None, 5.0, error="HTTP 503"),
    ]
    summary = summarize(samples)
    assert summary["samples"] == 3
    assert summary["failed"] == 1
    assert summary["mean_wer"] == pytest.approx(0.1)
    assert summary["exact_match_rate"] == pytest.approx(0.5)
    assert summary["latency_p50_s"] == 3.0
    assert summary["latency_p95_s"] == 5.0


def test_main_requires_a_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("VOICE_EVAL_TOKEN", raising=False)
    manifest = tmp_path / "manifest.json"
    manifest.write_text("[]")
    assert voice_eval.main(["--manifest", str(manifest)]) == 2


def test_main_reports_results_and_never_prints_the_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "ok.webm").write_bytes(b"\x1a\x45\xdf\xa3audio")
    (tmp_path / "bad.webm").write_bytes(b"\x1a\x45\xdf\xa3audio")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            [
                {"file": "ok.webm", "expected": SARONA_SENTENCE},
                {"file": "bad.webm", "expected": SARONA_SENTENCE},
            ]
        )
    )
    monkeypatch.setenv("VOICE_EVAL_TOKEN", "secret-token-value")
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["authorization"])
        if len(seen) == 1:
            return httpx.Response(200, json={"transcript": SARONA_SENTENCE})
        return httpx.Response(503, json={"error": {"code": "VOICE_UNAVAILABLE"}})

    real_client = httpx.Client
    monkeypatch.setattr(
        voice_eval.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    code = voice_eval.main(["--manifest", str(manifest)])

    out = capsys.readouterr().out
    assert code == 1  # one request failed
    assert seen == ["Bearer secret-token-value"] * 2
    assert "secret-token-value" not in out
    assert "HTTP 503 VOICE_UNAVAILABLE" in out
    assert "failed: 1" in out
    assert "mean_wer: 0.000" in out
