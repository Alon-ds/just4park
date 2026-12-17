"""Measure voice transcription accuracy and response time against a running ai-service.

Usage::

    VOICE_EVAL_TOKEN=<jwt> python -m scripts.voice_eval \
        --manifest recordings/manifest.json --api-base http://127.0.0.1:8004

The manifest is a JSON list of ``{"file": "<audio path relative to the manifest>",
"expected": "<what was said>"}`` entries. Record each phrase on the devices and browsers you
want to compare (Chrome desktop, Android, Safari and iPhone give different containers), and
keep the recordings and manifest out of the repository: they are voice data.

Reports word and character error rate, exact-match rate and p50/p95 latency. The token is read
from the environment and never printed.
"""

import argparse
import json
import math
import os
import re
import statistics
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import httpx

CONTENT_TYPES = {
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".wav": "audio/wav",
}
_NOISE = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> str:
    """Lowercase, drop Hebrew vowel marks and punctuation, collapse whitespace."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(_NOISE.sub(" ", stripped.lower()).split())


def edit_distance(a: list[str], b: list[str]) -> int:
    previous = list(range(len(b) + 1))
    for i, item_a in enumerate(a, start=1):
        current = [i]
        for j, item_b in enumerate(b, start=1):
            cost = 0 if item_a == item_b else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost))
        previous = current
    return previous[-1]


def word_error_rate(expected: str, actual: str) -> float:
    reference = normalize(expected).split()
    if not reference:
        return 0.0 if not normalize(actual) else 1.0
    return edit_distance(reference, normalize(actual).split()) / len(reference)


def char_error_rate(expected: str, actual: str) -> float:
    reference = list(normalize(expected))
    if not reference:
        return 0.0 if not normalize(actual) else 1.0
    return edit_distance(reference, list(normalize(actual))) / len(reference)


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return math.nan
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1)]


@dataclass
class Sample:
    file: str
    expected: str
    actual: str | None
    latency_s: float
    error: str | None = None


def summarize(samples: list[Sample]) -> dict[str, float | int]:
    transcribed = [s for s in samples if s.actual is not None]
    latencies = [s.latency_s for s in samples]
    return {
        "samples": len(samples),
        "failed": len(samples) - len(transcribed),
        "mean_wer": statistics.fmean(
            word_error_rate(s.expected, s.actual or "") for s in transcribed
        )
        if transcribed
        else math.nan,
        "mean_cer": statistics.fmean(
            char_error_rate(s.expected, s.actual or "") for s in transcribed
        )
        if transcribed
        else math.nan,
        "exact_match_rate": sum(
            normalize(s.expected) == normalize(s.actual or "") for s in transcribed
        )
        / len(transcribed)
        if transcribed
        else math.nan,
        "latency_p50_s": percentile(latencies, 0.5),
        "latency_p95_s": percentile(latencies, 0.95),
    }


def transcribe_file(
    client: httpx.Client, path: Path, language: str
) -> tuple[str | None, float, str | None]:
    content_type = CONTENT_TYPES.get(path.suffix.lower())
    if content_type is None:
        return None, 0.0, f"unsupported extension {path.suffix}"
    started = time.perf_counter()
    try:
        response = client.post(
            "/v1/voice/transcribe",
            files={"audio": (path.name, path.read_bytes(), content_type)},
            data={"language": language},
        )
    except httpx.HTTPError as exc:
        return None, time.perf_counter() - started, type(exc).__name__
    elapsed = time.perf_counter() - started
    if response.status_code != 200:
        code = response.json().get("error", {}).get("code", "") if response.content else ""
        return None, elapsed, f"HTTP {response.status_code} {code}".strip()
    return str(response.json()["transcript"]), elapsed, None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--api-base", default="http://127.0.0.1:8004")
    parser.add_argument("--language", default="he-IL")
    args = parser.parse_args(argv)

    token = os.environ.get("VOICE_EVAL_TOKEN", "")
    if not token:
        print("Set VOICE_EVAL_TOKEN to a valid access token.", file=sys.stderr)
        return 2
    entries = json.loads(args.manifest.read_text(encoding="utf-8"))
    samples: list[Sample] = []
    with httpx.Client(
        base_url=args.api_base, headers={"Authorization": f"Bearer {token}"}, timeout=30
    ) as client:
        for entry in entries:
            actual, latency, error = transcribe_file(
                client, args.manifest.parent / entry["file"], args.language
            )
            samples.append(Sample(entry["file"], entry["expected"], actual, latency, error))
            status = error or f"WER {word_error_rate(entry['expected'], actual or ''):.2f}"
            print(f"{entry['file']}: {latency:.2f}s {status}")
    for key, value in summarize(samples).items():
        print(f"{key}: {value:.3f}" if isinstance(value, float) else f"{key}: {value}")
    return 0 if all(s.error is None for s in samples) else 1


if __name__ == "__main__":
    raise SystemExit(main())
