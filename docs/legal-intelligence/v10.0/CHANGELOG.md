# Changelog

## V10.0-rc1 (2026-12-12)

- Audited the V9.2 research snapshot, source hashes, argument catalog and the V9 100-record evaluation file.
- Consolidated source metadata while preserving prior manifests and source originals; maintained fail-closed approval state.
- Documented that the official national offense-symbol dataset does not resolve Tel Aviv's internal parking notice codes; exact mapped count remains zero.
- Added 42 issue entries with issue-type distinctions and approval/research status; no entry activated.
- Added proposed model-independent `legal-drafting-v1.0.md` aligned with current Appeals output validator; documented V9 schema mismatch and Agent 2 integration gaps.
- Added 20 authored Hebrew scenario examples, explicitly not model outputs.
- Packaged the existing evaluation fixtures into development/held-out files and added offline integrity checks; no new scenarios or model runs.
- Replaced the project skill with V1.0 RC scope, source lifecycle, factual separation, argument, drafting, privacy, validation, maintenance and use rules.
- Added lead handover, acceptance report, counsel checklist, known limitations, Hebrew executive summary and integrity manifest.
- No application runtime, frontend, database, AWS, branch, deployment or external-submission changes.

## V1.0 RC final closure (2026-12-12)

- Added `FINAL-HANDOVER-HE.md` with the final Hebrew management and engineering transfer.
- Added `GIT-STAGING-PROPOSAL.md`; no staging, commit, push or merge was performed.
- Re-ran the offline validator and `git diff --check`; 24 release artifact hashes now verify.
- Formally transferred runtime integration and live acceptance to Agent 2, legal approval to qualified Israeli counsel, and release ownership to Shpitzer.
