# V4.5 Local Ownership and Reconciliation

Updated: 2026-12-08

## Canonical checkout

- Branch: `integration/canonical-5199`
- Local HEAD at the latest refresh: `964a7023fec75fe4bc878c9ca8f82db1cb30d919`
- `origin/integration/canonical-5199`: `644ae37f6983203361b7e421b2dd4c8542c9f7e8`; local branch is 1 commit ahead. The new local commit adds `scripts/seed_tariff_evidence.py` and `scripts/verify_tariff.py`; preserve it as existing work.
- The prior V4.4 checkpoint described `dcb4e9b92a45f93f3148c751e7643865561bdf4f`. HEAD is now one commit later; its only source diff is the SearchPage effect cleanup fix. The backend and `scripts/poll_gis.py` are unchanged from that image build revision.
- Relative to `origin/main`, this checkout is 32 commits ahead and 1 behind. No rebase, reset, push, or merge was performed by this execution.
- Docs PR #60 is merged; the local `docs/engineering/WORKFLOW.md` and `BACKLOG.md` are the current source of truth.

## PR ownership reconciliation

| PR | Current remote state | Local canonical evidence | Action |
|---|---|---|---|
| #71 booking requests | Open draft, head `33a09d44`, base `main`, dirty | Request, host approval, booking and listing service paths already exist locally. Approval currently confirms and records mock payment in the same request path; there is no durable expiring hold workflow. | Do not cherry-pick the overlapping PR. Complete local transactional hold/payment semantics and tests. |
| #93 verified pricing | Open, head `83ac9eab`, base `main`, dirty | Local versioned tariff model/repository, fail-closed public pricing, and the new local evidence scripts are present. The PR adds nullable quote totals and local arrival/weekend billing corrections in overlapping pricing and SearchPage files. | Preserve verified/null semantics. Compare each relevant behavior; do not import the branch wholesale. |
| #98 migration compatibility | Open draft, head `e8fc1434`, base `integration/canonical-5199`, clean | Current Alembic graph has one head, `a8f1d3c6e902`; its ancestry already includes the listing draft mergepoint `a4c2e1d8f907`. | No migration cherry-pick or merge revision is needed for the current graph. Add future schema only as a child of the refreshed head. |
| #102 canonical routing | Open draft, head equals this checkout, base `main`, clean | This checkout is the canonical integration itself. Proxy targets use isolated local ports 18101–18106. | Continue on this branch only; do not duplicate #102 or change remote PR state. |

## Runtime handoff

- Frontend 5199 is served from this checkout. The six canonical services are reachable at 18101–18106 and report database connectivity to isolated database `just4park_cp003_auth` on the isolated PostgreSQL container published at 55439.
- Existing service images are labeled `dcb4e9b92a45f93f3148c751e7643865561bdf4f`. Source comparison confirms that backend service files did not change between that SHA and HEAD; the later change is in `frontend/src/pages/SearchPage.tsx`.
- Previous GIS process PID 1758 was verified as `scripts.poll_gis` from `/Users/alon/Desktop/just4park-canonical-5199`, targeting `http://127.0.0.1:8002/v1/lots/ingest` with a 600-second interval. Its output log remains at its original path under `/private/tmp/claude-501/`; no log or worktree was removed. The verified process was stopped with SIGTERM after the target was confirmed.
- Canonical GIS poller now runs as `j4p-canonical-gis-poller-644ae37`, uses the existing GIS image (the poller source is unchanged since its image revision), sends the protected ingest request to isolated public-lots port 18102, and retains the 600-second interval. Its first cycle returned HTTP 200 and upserted 94 lots plus 94 occupancy snapshots. The failed default-command launch is preserved as `j4p-failed-gis-poller-default-command-644ae37`; it made no ingest request.
- An external in-flight shell was found writing to the previous host LaunchAgent/log paths. That specific shell and its `cat` child were stopped after process identity verification. The LaunchAgent is not loaded. Its existing stdout/stderr files remain present and were 0 bytes on the final stat; the append-only `gis_poller.log` remains present (171 bytes). The canonical Docker poller is the sole active recurring poller.
- The historical database on port 5433 was not targeted or modified during this handoff.

## Uncommitted work observed

At initial reconciliation time, these paths were untracked and being written by another local task. That task committed them as `964a7023`; preserve the commit:

- `docs/superpowers/plans/2026-12-08-v45-marketplace-execution.md`
- `scripts/seed_tariff_evidence.py`
- `scripts/verify_tariff.py`

The pricing scripts are outside this marketplace handoff scope and were not edited by the marketplace changes.
