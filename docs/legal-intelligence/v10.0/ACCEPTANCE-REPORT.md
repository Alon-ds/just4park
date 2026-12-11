# Acceptance report — V10.0 RC1

Date: 2026-12-12. Scope: offline artifacts, research inventory and proposed engineering handoff. No application runtime was modified.

## Results

| Check / evidence | Result |
|---|---|
| Root and branch | `/Users/alon/just4park`, `devloper` verified before edits. |
| V9.2 artifacts | Inventory contains README, maps, source inventory/acquisition manifest, 42-item JSON catalog, case notes, two experience records, prompt/prosecutor/drafting docs and nine source PDFs. |
| V9 dataset | 100 JSONL records parse; unique IDs 100; split counts dev 80, heldout 20; categories 96 ordinary, 2 administrative two-wheel, 1 bus lane, 1 unknown. |
| V10 split package | Copies compare record-for-record to V9 source; 80 dev, 20 held-out. No model was run. |
| Source registry | Unique source IDs; all records report counsel status; approved count 0 and active count 0. |
| PDF integrity | Nine retained V9.2 PDF byte counts and SHA-256 values verified against manifest. |
| Argument library | 42 unique IDs; required fields present; all entries not approved; every structured source ID resolves in registry. |
| Case library | Two full decision records, two incomplete records and two Ombudsman records remain distinguished. |
| Reference drafts | 20 unique IDs; authored examples marked synthetic and not model output; legal review not approved. |
| Prompt contract | Proposed prompt and schema checked against `StructuredDraftOutput`/validator field names and bounds in current source. Semantic legal entailment is not tested by this check. |
| Privacy scan | No obvious real identity number, email, phone or credential patterns found in authored V10 JSON/JSONL/text. Public originals retained as legal-source materials. |
| Diff whitespace | `git diff --check` passed for task files at final check. |
| Application tests | Not run; no application code changed. |
| Live model / Bedrock | Not run. No paid call. |
| Live municipal submission | Not run. |
| Counsel review | Not performed; explicit approval count remains zero. |

## Exact legal coverage

- Tel Aviv notice-code to offense/provision/fine mappings: **0**.
- V9.2 full decision texts reviewed: **2** (one government-hosted, one full copy on secondary legal publisher).
- V9.2 incomplete transcripts: **2**, excluded from full decision count.
- Official Ombudsman experiences: **2**, not judicial precedents.
- Counsel-approved sources: **0**; active legal sources: **0**.
- V9 model-quality/rubric score: **not available**; V10 live model evaluations: **0**.

## Status

- **Engineering handover:** GREEN for technical review of the artifact package, subject to Agent 2 review. This is not a runtime release.
- **Legal knowledge coverage:** RED/INCOMPLETE for legal-facing use.
- **Source verification:** AMBER; research verification exists for limited documents, but exact historical statutory sources and code schedules remain incomplete.
- **Qualified legal approval:** BLOCKED (none).
- **Live model quality:** UNVERIFIED (no model evaluation).
- **Production readiness:** BLOCKED.

## Standalone checks

Run `python3 docs/legal-intelligence/v10.0/scripts/validate_package.py`. The script is the reproducible record for JSON/JSONL parsing, split/source reference checks, hashes, approval gates and privacy patterns. It does not establish legal correctness, runtime behavior or data access control.
