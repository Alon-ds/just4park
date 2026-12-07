# Appeals Epic 2 Remediation and Epic 3 Integration Report

## Baseline

- Branch: `claude/appeals-epic2`
- Baseline SHA: `5efbe040`
- Remediation branch: `claude/appeals-epic2-remediation`
- Date: 2026-12-07

## Remediation Matrix

| ID | Severity | Finding | Root Cause | Resolution | Test | Status |
|----|----------|---------|------------|------------|------|--------|
| R-01 | Critical | `DEADLINE_DAYS=90` wrong for cancellation | Conflated cancellation (30d) and trial (90d) | Split into `CANCEL_DEADLINE_DAYS=30` and `TRIAL_DEADLINE_DAYS=90` | `TestDeadlines::test_cancel_deadline_is_30_days` | Done |
| R-02 | Critical | `tel_aviv.md` states "90 days" for cancellation | Same conflation | Rewrote with separate `[tlv-cancel-deadline]` (30d) and `[tlv-trial-deadline]` (90d) sections | `TestKnowledgeBase::test_cancel_deadline_says_30_days` | Done |
| R-03 | High | Fine amounts (250, 500, 100 NIS) unverified | No official source found | Removed specific amounts, marked section `[UNVERIFIED]` | `TestKnowledgeBase::test_fine_types_marked_unverified` | Done |
| R-04 | High | Violation code sections 72, 55-57, 228-231 unverified | No authoritative legal source URL | Marked as `[UNVERIFIED]` in knowledge base, source registered as unverified in legal registry | `TestLegalSources::test_section72_is_unverified` | Done |
| R-05 | High | Scooter procedures claimed identical to parking | Municipal page indicates different timelines | Marked `[UNVERIFIED]`, added explicit warning not to apply parking deadlines | `TestKnowledgeBase::test_scooter_marked_unverified` | Done |
| R-06 | Medium | Parking hours "09:00-19:00" wrong | Incorrect data | Corrected to 08:00-19:00 citywide, 08:00-21:00 center | Knowledge base content verified | Done |
| R-07 | Medium | No legal source registry | Missing provenance | Created `legal_sources.py` with structured `LegalSource` dataclass and registry | `TestLegalSources` (6 tests) | Done |
| R-08 | Medium | Classification uses arbitrary confidence numbers | No documented validation | Replaced with `ClassificationStatus` enum (classified/ambiguous/unknown/unsupported/requires_confirmation) | `TestClassifyConflicts` (3 tests) | Done |
| R-09 | Medium | `normalize_authority` substring matching false positives | "תל אביב" in an address matched | Changed to exact match against full normalized input | `TestNormalizeAuthorityFalsePositives` (2 tests) | Done |
| R-10 | Medium | `check_deadline` uses violation_date, not receipt | Legally incorrect basis | New `check_deadlines()` uses receipt_date when available, falls back with warning | `TestDeadlines::test_cancel_deadline_from_receipt` | Done |

## Verified Legal Sources

| Source ID | Authority | URL | Status | Excerpt |
|-----------|-----------|-----|--------|---------|
| tlv-cancel-page-2026 | tel_aviv | tel-aviv.gov.il/About/Pages/CancelReports.aspx | Verified | Cancel 30d, trial 90d, bus-lane restrictions |
| tlv-tickets-en-2026 | tel_aviv | tel-aviv.gov.il/en/Live/Transportation/Pages/TicketsandTowing.aspx | Verified | Nullify 30d, trial 90d, payment 90d |
| tlv-parking-page-2026 | tel_aviv | tel-aviv.gov.il/Residents/Transportation/Pages/Parking.aspx | Verified | 9 zones, hours 08:00-19:00/21:00 |
| tlv-section72-codes | tel_aviv | (none) | Unverified | Section 72 parking codes |
| tlv-scooter-codes | tel_aviv | (none) | Unverified | Sections 55-57 scooter codes |

## Unsupported Claims Removed or Quarantined

1. **Fine amounts** (250, 500, 100 NIS): Removed from knowledge base.
2. **Section 72 codes**: Retained for classification but marked UNVERIFIED.
3. **Sections 55-57, 228-231**: Retained for classification, marked UNVERIFIED.
4. **Scooter "same process" claim**: Replaced with explicit uncertainty warning.
5. **90-day cancellation deadline**: Corrected to 30 days.
6. **"Violation date" as deadline basis**: Corrected to receipt date.

## Classification Improvements

- Replaced `float confidence` with `ClassificationStatus` enum.
- Added conflict detection when code and keyword disagree.
- Keyword-only classification now returns `requires_confirmation=True`.
- Added `_classify_by_code()` and `_classify_by_keyword()` as separate functions.

## Authority Resolution Improvements

- Changed from substring matching to exact alias matching.
- Added prefix stripping for "עיריית"/"עירית" as a second pass.
- Street addresses containing city names no longer false-match.

## Database Schema Changes

Migration `b8f4a2c1d9e3` adds 11 nullable columns to `appeals`:
- `fine_type`, `classification_status`, `classification_method`
- `classification_evidence` (JSONB), `classification_conflicts` (JSONB)
- `authority_key`, `authority_resolution_status`
- `classified_at`, `user_confirmed_at`
- `user_corrections` (JSONB), `knowledge_base_version`

All nullable — existing records unaffected.

## Pipeline Integration

Classification wired into `create_from_upload()` in `appeals.py`:
- After successful extraction, `classify_fine(fields)` runs.
- Authority normalized from extracted `authority`/`issuing_body` fields.
- Results persisted on the Appeal row immediately.
- Backward-compatible `check_deadline()` wrapper preserved for existing drafting code.

## Tests

| Suite | Count | Result |
|-------|-------|--------|
| test_classification.py | 65 | All pass |
| test_drafting.py | 11 | All pass |
| Total logic tests | 76 | All pass |
| Ruff check | - | Clean |
| Ruff format | - | Clean |

## New Knowledge Base Sections

- `[tlv-cancel-deadline]`: 30-day cancellation request deadline.
- `[tlv-trial-deadline]`: 90-day trial request deadline.
- `[tlv-payment]`: Payment deadline and penalty escalation.
- `[tlv-bus-lane]`: Bus-lane fines under 2024 administrative traffic law.

## Changed Files

1. `services/appeals_service/rules/tel_aviv.md` — Rewritten with verified sources.
2. `services/appeals_service/services/rules.py` — Split deadlines, fix authority matching.
3. `services/appeals_service/services/classification.py` — Status enum, conflict detection.
4. `services/appeals_service/services/legal_sources.py` — New: legal source registry.
5. `services/appeals_service/services/appeals.py` — Wire classification into pipeline.
6. `services/shared/models/appeal.py` — Add classification columns.
7. `alembic/versions/b8f4a2c1d9e3_add_classification_fields.py` — New migration.
8. `tests/appeals_service/test_classification.py` — 65 tests (was 40).
9. `tests/appeals_service/test_drafting.py` — Updated deadline expectations.
10. `docs/audits/appeals-epic2-remediation-epic3-integration.md` — This report.

## Remaining Blockers

1. **DB integration tests**: Require `.env` with correct DB credentials in worktree.
2. **Migration verification**: Cannot run against live DB without Docker.
3. **Frontend integration** (Phase 11): Not started.
4. **Playwright E2E** (Phase 12): Not started.
5. **Security audit** (Phase 13): Not started.
6. **Independent Codex review**: Required before merge.

## Rollback

Migration `b8f4a2c1d9e3` has a `downgrade()` that drops all added columns.
All changes are additive — no existing columns modified or removed.
