#!/usr/bin/env python3
"""Offline structural/integrity checks for the Legal Agent V10.0 RC package."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PKG = ROOT / "docs/legal-intelligence/v10.0"
errors: list[str] = []
checks: list[str] = []


def fail(msg: str) -> None:
    errors.append(msg)


def check(msg: str) -> None:
    checks.append(msg)


def load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        fail(f"{p.relative_to(ROOT)} JSON: {e}")
        return None


def load_jsonl(p: Path):
    rows = []
    try:
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                fail(f"{p.relative_to(ROOT)}:{n} blank JSONL line")
                continue
            try:
                rows.append(json.loads(line))
            except Exception as e:
                fail(f"{p.relative_to(ROOT)}:{n} JSONL: {e}")
    except Exception as e:
        fail(f"{p.relative_to(ROOT)} read: {e}")
    return rows


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


# Parse all package JSON and JSONL files.
for p in sorted(PKG.rglob("*.json")):
    load_json(p)
for p in sorted(PKG.rglob("*.jsonl")):
    load_jsonl(p)
check("all JSON and JSONL files parse")
reg = load_json(PKG / "consolidated-source-registry.json") or {}
source_records = reg.get("sources", [])
source_ids = [x.get("source_id") for x in source_records]
if len(source_ids) != len(set(source_ids)):
    fail("duplicate source_id in consolidated registry")
if reg.get("counts", {}).get("records") != len(source_records):
    fail("registry declared source count mismatch")
if any(
    x.get("counsel_review_status") == "approved"
    or x.get("verification_status") == "approved"
    or x.get("lifecycle") == "active"
    for x in source_records
):
    fail("source marked approved/active without release gate")
if reg.get("counts", {}).get("active") != 0 or reg.get("counts", {}).get("approved") != 0:
    fail("registry aggregate must remain zero approved/active")
check(f"{len(source_ids)} unique registry source IDs; all remain inactive")
arg = load_json(PKG / "argument-library.json") or {}
entries = arg.get("entries", [])
arg_ids = [x.get("id") for x in entries]
if len(arg_ids) != len(set(arg_ids)):
    fail("duplicate argument IDs")
if arg.get("count") != len(entries):
    fail("argument declared count mismatch")
required = {
    "id",
    "title_he",
    "applies_to",
    "conditions",
    "evidence",
    "law_sources",
    "judgments",
    "counterarguments",
    "questions",
    "avoid",
    "safe_example",
    "factual_fallback",
    "issue_type",
    "source_ids",
    "research_status",
    "legal_approval_status",
}
source_id_set = set(source_ids)
for x in entries:
    if not required.issubset(x):
        fail(f"argument {x.get('id')} missing fields {sorted(required - set(x))}")
    for sid in x.get("source_ids", []):
        if sid not in source_id_set:
            fail(f"argument {x.get('id')} has unresolved source ID {sid}")
    if x.get("legal_approval_status") != "not_approved":
        fail(f"argument {x.get('id')} approval must remain not_approved")
check(f"{len(entries)} unique argument entries; source IDs resolve; all unapproved")
# PDF hashes and byte lengths.
acq = load_json(ROOT / "docs/legal-intelligence/v9.2/source-acquisition-manifest.json") or {}
for item in acq.get("source_files", []):
    p = ROOT / "docs/legal-intelligence/v9.2/source-originals" / item["file"]
    if not p.is_file():
        fail(f"missing retained source: {p}")
    else:
        b = p.read_bytes()
        sha = hashlib.sha256(b).hexdigest()
        if len(b) != item.get("byte_length"):
            fail(f"byte length mismatch: {p.name}")
        if sha != item.get("sha256"):
            fail(f"SHA-256 mismatch: {p.name}")
check(f"{len(acq.get('source_files', []))} retained PDF byte lengths and hashes verified")
# Evaluation fixture preservation/split and held-out count.
old = load_jsonl(ROOT / "docs/legal-intelligence/v9/synthetic-evaluation.jsonl")
dev = load_jsonl(PKG / "evaluation/development.jsonl")
held = load_jsonl(PKG / "evaluation/heldout/heldout.jsonl")
old_ids = [x.get("case_id") for x in old]
if len(old) != 100 or len(set(old_ids)) != len(old):
    fail("V9 evaluation not exactly 100 unique records")
if any(
    x.get("synthetic") is not True
    or not x.get("scenario")
    or not x.get("expected")
    or not isinstance(x.get("hard_failures"), list)
    for x in old
):
    fail("evaluation fixture schema/grounded expected behavior fields invalid")
if not any("prompt_injection" in x.get("scenario", "") for x in old):
    fail("evaluation corpus lacks prompt-injection scenario")
if (
    sum(x.get("split") == "dev" for x in old) != 80
    or sum(x.get("split") == "heldout" for x in old) != 20
):
    fail("V9 split count mismatch")
if [x for x in old if x.get("split") == "dev"] != dev:
    fail("development split differs from V9 source")
if [x for x in old if x.get("split") == "heldout"] != held:
    fail("heldout split differs from V9 source")
check("100 V9 scenarios preserved exactly as 80 development + 20 held-out records")
# Reference drafts and case counts.
refs = load_jsonl(PKG / "reference-drafts.jsonl")
rids = [x.get("draft_id") for x in refs]
if len(refs) < 20 or len(rids) != len(set(rids)):
    fail("reference drafts require >=20 unique IDs")
for x in refs:
    if not x.get("synthetic_authored_example") or "not Sonnet/model output" not in x.get(
        "authorship", ""
    ):
        fail(f"reference {x.get('draft_id')} not labeled authored synthetic")
    if x.get("legal_review_status") != "not_approved":
        fail(f"reference {x.get('draft_id')} approval state incorrect")
case = load_json(PKG / "case-library.json") or {}
for x in case.get("records", []):
    if x.get("source_id") and x["source_id"] not in source_id_set:
        fail(f"case record {x.get('case_id')} has unresolved source ID {x['source_id']}")
if (
    case.get("full_decision_texts"),
    case.get("incomplete_transcripts"),
    case.get("ombudsman_records"),
) != (2, 2, 2):
    fail("case library source class counts mismatch")
check(f"{len(refs)} authored references and separated case record classes verified")
# Output schema and prompt compatibility with actual service model.
schema = load_json(PKG / "schemas/appeals-output.schema.json") or {}
props = set(schema.get("properties", {}))
expected = {
    "body",
    "claims",
    "supporting_fact_ids",
    "legal_source_ids",
    "missing_information",
    "conflicts",
    "warnings",
    "requires_user_confirmation",
}
if props != expected:
    fail(f"output properties mismatch: {props}")
prompt = (PKG / "legal-drafting-v1.0.md").read_text(encoding="utf-8")
for key in expected:
    if f"`{key}`" not in prompt:
        fail(f"prompt omits output key {key}")
service = (ROOT / "services/appeals_service/services/drafting.py").read_text(encoding="utf-8")
for field in [
    "body: str",
    "claims: list[DraftClaim]",
    "supporting_fact_ids: list[str]",
    "legal_source_ids: list[str]",
    "missing_information: list[str]",
    "conflicts: list[str]",
    "warnings: list[str]",
    "requires_user_confirmation: bool",
]:
    if field not in service:
        fail(f"current service output model changed/missing: {field}")
if 'LEGAL_PROMPT_VERSION = "israeli-parking-legal-agent-v0.1-adapted-1"' not in service:
    fail("current prompt version differs from handoff assumption; review contract")
# Validate synthetic contract examples against the handoff schema's essential closed-object rules.
examples = load_json(PKG / "schemas/contract-examples.json") or {}
required_out = expected
valid = examples.get("valid_output", {})
invalid = examples.get("invalid_output", {})


def output_shape_ok(x):
    if not isinstance(x, dict) or set(x) != required_out:
        return False
    if not isinstance(x.get("body"), str) or not 20 <= len(x["body"]) <= 8000:
        return False
    if not isinstance(x.get("claims"), list) or not 1 <= len(x["claims"]) <= 30:
        return False
    allowed_claim = {
        "text",
        "kind",
        "supporting_fact_ids",
        "supporting_source_ids",
        "source_quotes",
    }
    for c in x["claims"]:
        if (
            not isinstance(c, dict)
            or set(c) != allowed_claim
            or c.get("kind") not in {"fact", "argument", "legal", "request"}
        ):
            return False
        if not all(
            isinstance(c.get(k), list)
            for k in ["supporting_fact_ids", "supporting_source_ids", "source_quotes"]
        ):
            return False
        for q in c["source_quotes"]:
            if (
                not isinstance(q, dict)
                or set(q) != {"fact_id", "source_id", "quote"}
                or bool(q.get("fact_id")) == bool(q.get("source_id"))
                or not isinstance(q.get("quote"), str)
            ):
                return False
    return " ".join(x["body"].split()) == " ".join(" ".join(c["text"] for c in x["claims"]).split())


if not output_shape_ok(valid):
    fail("valid contract example fails structural schema checks")
if output_shape_ok(invalid):
    fail("invalid contract example unexpectedly passes structural schema checks")
check("valid/invalid contract examples tested against structural schema rules")
check(
    "V1.0 candidate field names align with inspected current output model; prompt remains unactivated"
)
# Source registry references in case library and recorded statuses.
for x in source_records:
    for k in [
        "source_id",
        "title",
        "authority",
        "url",
        "jurisdiction",
        "publication_date",
        "effective_from",
        "effective_to",
        "relevant_sections",
        "exact_supporting_text",
        "sha256",
        "byte_length",
        "verification_status",
        "counsel_review_status",
        "lifecycle",
    ]:
        if k not in x:
            fail(f"registry record {x.get('source_id')} missing field {k}")
    if x.get("counsel_review_status") == "approved" or x.get("lifecycle") == "active":
        fail(f"registry source {x.get('source_id')} improperly active")
# Internal relative markdown links.
link_re = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
for p in PKG.rglob("*.md"):
    for target in link_re.findall(p.read_text(encoding="utf-8")):
        target = target.strip().split("#", 1)[0]
        if not target or target.startswith(("http://", "https://", "mailto:")):
            continue
        if not (p.parent / target).resolve().exists():
            fail(f"unresolved link in {p.relative_to(ROOT)}: {target}")
check("relative Markdown references resolve")
# Privacy scan on authored V10 text and JSON only; legal source originals are public documents.
scan_files = list(PKG.rglob("*.md")) + list(PKG.rglob("*.json")) + list(PKG.rglob("*.jsonl"))
patterns = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (
        "labeled Israeli ID number",
        re.compile(r"(?:ת\.?ז\.?|תעודת\s+זהות|מספר\s+זהות)\s*[:#-]?\s*\d{5,9}"),
    ),
    ("Israeli mobile number", re.compile(r"(?<!\d)(?:\+972[- ]?|0)5\d(?:[- ]?\d){7,8}(?!\d)")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("bearer credential", re.compile(r"(?i)\bauthorization\s*:\s*bearer\s+[A-Za-z0-9._~-]{16,}")),
]
for p in scan_files:
    text = p.read_text(encoding="utf-8")
    for label, pat in patterns:
        if pat.search(text):
            fail(f"possible {label} in {p.relative_to(ROOT)}")
check("authored artifact privacy-pattern scan complete (public source PDFs excluded)")
# Exact Tel Aviv code coverage must stay zero.
off = load_json(PKG / "offense-code-coverage.json") or {}
if off.get("verified_mapping_count") != 0 or off.get("approval_status") != "not_approved":
    fail("offense code count/approval must remain fail-closed")
check("Tel Aviv code mapping coverage correctly remains zero")
# Verify reproducible release artifact hashes, excluding the manifest's self-hash.
release = load_json(PKG / "RELEASE-MANIFEST.json")
if release:
    entries = release.get("artifact_checksums_excludes_this_manifest", [])
    expected_paths = {x["path"] for x in entries}
    actual_paths = {
        str(p.relative_to(ROOT))
        for p in PKG.rglob("*")
        if p.is_file() and p.name != "RELEASE-MANIFEST.json"
    }
    if expected_paths != actual_paths:
        fail(
            f"release artifact list mismatch (missing {expected_paths - actual_paths}; unlisted {actual_paths - expected_paths})"
        )
    for x in entries:
        p = ROOT / x["path"]
        if not p.is_file():
            fail(f"release checksum path missing: {x['path']}")
        else:
            b = p.read_bytes()
            if len(b) != x.get("byte_length") or hashlib.sha256(b).hexdigest() != x.get("sha256"):
                fail(f"release artifact checksum mismatch: {x['path']}")
    if release.get("branch") != "devloper":
        fail("release manifest branch mismatch")
check(
    f"{len(release.get('artifact_checksums_excludes_this_manifest', [])) if release else 0} release artifact hashes verified"
)
# Record status summary.
if errors:
    print("FAIL")
    for e in errors:
        print("-", e)
    sys.exit(1)
print("PASS")
for c in checks:
    print("-", c)
