# Canonical release status

Snapshot: 2026-12-07 (Asia/Jerusalem). The owner-selected product baseline is
`integration/canonical-5199`, served through the existing local 5199 frontend.
This report summarizes repository and CI evidence. Runtime observations and
browser results remain documented in [final-system-integration.md](final-system-integration.md).

## Repository relationship

At this snapshot, `origin/main` is `64c3dcd7` and the canonical integration
branch is `f1355bac`. `main` is an ancestor of canonical, so every commit
reachable from current `main` is also reachable from canonical. This graph
fact does not establish that every open pull request or proposed UI change is
present; those require source-level reconciliation.

The original advanced frontend checkpoint `89167722` remains part of the
canonical history. The existing 5199 process was preserved during this audit.
A running process must still be tied to its source SHA before making a claim
about its exact served build.

## Current validation

On canonical head `f1355bac`, [CI run 47713075101](https://github.com/Alon-ds/just4park/actions/runs/47713075101)
passed Test, Typecheck, Frontend, and Frontend Search V2 E2E. Lint failed
because pinned Ruff 0.8.6 would reformat
`tests/appeals_service/test_extraction.py`. The paired
[integration run 47713075085](https://github.com/Alon-ds/just4park/actions/runs/47713075085)
passed. These runs do not establish release readiness while Lint is red.

[PR #98](https://github.com/Alon-ds/just4park/pull/98) contains the pinned Ruff
formatting correction and a no-operation Alembic merge revision. Its latest
head also restores the original parent of the already-published listing draft
migration after a concurrent canonical commit changed that parent. The earlier
Claude Code review covered the prior PR head; the updated head needs fresh
CI and independent re-review before any merge.

## Data and product gates

- Preserve the operational PostgreSQL database and the original GIS export.
  No populated database migration was run for this report. Before upgrading
  an existing database, inspect the `listings.address` and `spot_size` values
  affected by the older `db032c178e4d` migration and validate preservation
  in a disposable copy.
- Compose config currently specifies a 600-second GIS poll interval. This
  alone does not enforce one persisted observation per lot per UTC ten-minute
  window or prove that only one collector is active. [PR #97](https://github.com/Alon-ds/just4park/pull/97)
  remains incomplete on those requirements.
- Raw GIS tariff fields do not verify operator billing rules. Unknown prices
  remain unavailable. Production forecasts remain disabled pending the
  established release gate.
- Manual appeal submission and marketplace authorization protections remain
  mandatory. No deployment, live database mutation, or production model
  activation is part of this report.

## Promotion order

1. Reconcile the open pull requests against the current canonical source and
   retain only missing, approved behavior. The historical PR matrix is in
   [pr-reconciliation-matrix.md](pr-reconciliation-matrix.md); patch counts
   alone do not prove functional equivalence.
2. Obtain independent review and green CI on the exact canonical candidate.
3. Validate schema upgrade and representative user flows with disposable or
   approved test data, preserving the active 5199 service.
4. Promote the reviewed canonical commit through PR #96 using the repository's
   owner approval and two-agent merge rules. Confirm `main` points to the
   tested commit and document the operational startup source.

The original Hebrew-language owner report was preserved outside the repository
at `~/Downloads/just4park-final-release-report-he-2026-12-07.md` before this
English-only source replaced it. Its SHA256 is
`f750c9ac500ae7f5b7fa2f34d9ff5a2e65806d5e572825ff284c591a430e5fe0`.
