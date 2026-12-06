# Pull Request Reconciliation Matrix

- Date: 2026-12-07
- Reference branch: `integration/canonical-5199` at `bf80d6a8533dd128f69f94323c5b05193a0b1f73`
- Scope: every open pull request in `Alon-ds/just4park`

## Method

For each open pull request's head branch, measured against the canonical tip:

- `unique` = `git rev-list --count HEAD..origin/<branch>`, commits the branch has that
  canonical does not.
- `unapplied` = count of `+` lines from `git cherry HEAD origin/<branch>`, patches whose
  change is not already present in canonical by any commit. This is the meaningful
  number, because it ignores commits that were rebased or re-authored.

`unapplied = 0` means canonical already contains the branch's entire contribution, so the
pull request is superseded and should be closed rather than reviewed or merged.

## Matrix

| PR | Head branch | Base | State | Mergeable | unique | unapplied | Disposition |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 99 | `codex/reconciliation-inventory-20261207` | `codex/canonical-migration-ci-fix-20261207` | DRAFT | MERGEABLE | 2 | 2 | Documentation only, stacked on #98. Handle after #98. |
| 98 | `codex/canonical-migration-ci-fix-20261207` | `integration/canonical-5199` | DRAFT | MERGEABLE | 1 | 1 | **REQUIRED.** Sole fix for both CI failures on #96. Reviewed and independently verified; awaiting owner approval. |
| 97 | `fix/gis-ten-minute-cadence` | `integration/canonical-5199` | DRAFT | MERGEABLE | 4 | 4 | The 600-second cadence change is already applied in canonical's `docker-compose.yml`. The remaining commits are not. Re-scope or close. |
| 96 | `integration/canonical-5199` | `main` | OPEN | MERGEABLE | n/a | n/a | **The release PR.** Blocked on #98 and on explicit owner merge approval. |
| 93 | `codex/host-marketplace-pricing-current` | `main` | OPEN | MERGEABLE | 3 | 2 | Targets the older `main` product. Superseded in intent by canonical. Close. |
| 92 | `claude/stabilization` | `main` | OPEN | CONFLICTING | 18 | 13 | Conflicts with canonical. Do not merge into the release. Re-evaluate after the release. |
| 88 | `recovery/working-site-20261206-184701` | `main` | OPEN | MERGEABLE | 13 | 11 | Recovery branch for the older product. Must not replace canonical. Close. |
| 82 | `codex/arrival-forecast-integration` | `codex/review-remediation` | DRAFT | MERGEABLE | 11 | 11 | Based on a superseded branch. Rebase onto canonical or close. |
| 81 | `claude/frontend-release-hardening` | `codex/review-remediation` | OPEN | CONFLICTING | 0 | 0 | **Fully contained in canonical. Close as superseded.** |
| 80 | `claude/review-remediation` | `main` | OPEN | CONFLICTING | 0 | 0 | **Fully contained in canonical. Close as superseded.** |
| 79 | `codex/remove-sensitive-ocr-fixture` | `codex/integration-merge-readiness` | DRAFT | MERGEABLE | 1 | 1 | Removes a tracked local fixture. Worth keeping; rebase onto canonical. |
| 78 | `codex/webp-container-validation` | `codex/integration-merge-readiness` | DRAFT | MERGEABLE | 1 | 1 | Input-validation hardening. Worth keeping; rebase onto canonical. |
| 77 | `claude/fix-vitest-localstorage` | `codex/integration-merge-readiness` | OPEN | MERGEABLE | 1 | 1 | Canonical's vitest suite is green on Node 25 without it. Verify necessity, then rebase or close. |
| 76 | `codex/acceptance-responsive-overflow` | `codex/integration-merge-readiness` | DRAFT | MERGEABLE | 1 | 1 | UI fix. Rebase onto canonical. |
| 75 | `codex/research-tournament` | `codex/integration-merge-readiness` | DRAFT | MERGEABLE | 1 | 1 | Offline prediction research, does not affect served output. Rebase onto canonical. |
| 73 | `codex/chatgpt-availability-typecheck-fix` | `main` | DRAFT | CONFLICTING | 3 | 2 | Marked CI ONLY - DO NOT MERGE by its author. Close. |
| 72 | `codex/integration-merge-readiness` | `main` | DRAFT | CONFLICTING | 0 | 0 | **Fully contained in canonical. Close as superseded.** |
| 71 | `codex/booking-requests-phase2` | `main` | DRAFT | CONFLICTING | 3 | 2 | Conflicting. Re-evaluate against canonical after the release. |
| 70 | `claude/ui-sprint-phase1` | `main` | OPEN | CONFLICTING | 11 | 11 | Conflicting UI work predating canonical. Must not overwrite canonical UI. Re-evaluate after the release. |
| 67 | `codex/pr63-findings` | `worktree-claude+pr1-smart-search-ui` | OPEN | CONFLICTING | 4 | 4 | Stacked on #63, which is itself conflicting. Close with #63. |
| 65 | `audit/production-readiness-2026-12` | `main` | DRAFT | MERGEABLE | 1 | 1 | The JWT secret-length guard it adds is already active in canonical. Keep only the report, or close. |
| 63 | `worktree-claude+pr1-smart-search-ui` | `main` | OPEN | CONFLICTING | 3 | 2 | Superseded by canonical's search and personalization work. Close. |
| 62 | `codex/advanced-prediction-research-v2` | `main` | OPEN | CONFLICTING | 8 | 8 | Offline research. Rebase onto canonical after the release. |
| 56 | `codex/smart-parking-ranking-v2` | `main` | OPEN | CONFLICTING | 1 | 0 | **Contribution already present in canonical. Close as superseded.** |
| 55 | `codex/pricing-api-fixes` | `codex/pricing-api` | OPEN | CONFLICTING | 1 | 1 | Stacked on a branch with no open PR. Rebase onto canonical or close. |
| 54 | `fix/geolocation-origin-fallback` | `main` | OPEN | CONFLICTING | 8 | 7 | Canonical already has a GPS fallback in `SearchPage.tsx`. Verify overlap, then close or rebase. |

## Summary

- Required for the release: **1** (#98).
- The release PR itself: **1** (#96).
- Fully superseded, safe to close now: **5** (#81, #80, #72, #56, and #63 together with its
  dependent #67).
- Targets the older product and must not replace canonical: **3** (#93, #88, #73).
- Worth keeping, needs a rebase onto canonical: **6** (#79, #78, #76, #75, #62, #55).
- Needs re-evaluation after the release: **4** (#92, #71, #70, #54).
- Documentation or audit only: **3** (#99, #97, #65).

No pull request was closed, merged or modified while producing this matrix. Every
disposition is a recommendation for the owner.

## Confirmation that nothing is lost

`main` is 0 commits ahead of canonical and canonical is 148 commits ahead of `main`.
No commit reachable from `main` is absent from `integration/canonical-5199`, so promoting
canonical to `main` discards no merged work.
