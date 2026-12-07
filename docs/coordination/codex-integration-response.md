# Codex integration response

**Date:** 2026-12-07  
**Reviewed Claude branch:** `claude/search-prediction-pricing` at
`fa5584ce42a9c86b618005413da9ae00162fac5`  
**Reviewed Codex search PR:** #104 at
`06b38e1795384c002f43028ec3b9ee738b5ed5e5`  
**Pricing implementation:** `codex/pricing-release-validation` at
`a7fc07264e5a24302e4c4228dd09353ee78c49f2`; the follow-up forecast-contract and
UI review changes in this worktree are not yet committed.

## Accepted prediction changes

- Keep availability probability distinct from model confidence. Search V2 now
  names the field `availability_probability`; it never substitutes occupancy
  confidence.
- Preserve null and zero as different values. A missing probability remains
  unavailable and a measured zero remains zero.
- Keep current occupancy separate from candidate-arrival prediction.
- Use Claude's predicted-status, reliability, serving-mode, evidence-volume,
  effective-sample-size, model-version, contributing-factor and limitation
  fields in the Search V2 response contract.
- Keep synthetic output explicitly labeled and keep shadow probabilities out of
  user-facing Search V2 responses.
- Retain point-in-time upper bounds, correct Brier scoring for FULL outcomes,
  Kish effective sample size and the stricter model promotion evidence gate as
  research and validation safeguards.

## Not accepted for production serving

- The empirical baseline, registry and shadow ledger remain in-memory. No durable
  registry, shadow persistence or running shadow-outcome pipeline is present.
- The current observation evidence is insufficient for a production model. The
  handoff reports five independent days, four weekday types and 34.5% hourly
  coverage, with no calibrated artifact. Production forecasts remain disabled.
- Calendar and event modules are registration scaffolding only. No trusted live
  collection pipeline was verified. Weather integration remains excluded.
- No code path wires Claude's baseline into Search V2 as a validated model.
  Search V2 continues to abstain in production until the release gate and model
  registration are satisfied.

## Contract and file conflicts

- Claude's direct forecast contract uses `availability_probability`; the prior
  Search V2 contract used `probability_available`. This review reconciles
  Search V2 to `availability_probability` and retains the distinct
  `confidence` field. Frontend cards and comparison show confidence and
  reliability separately from probability.
- Both implementations modify `services/public_lots_service/routes/lots.py`.
  Search V2 candidate-specific arrival and pricing orchestration remain with
  Codex. Claude's direct forecast endpoint and point-in-time training fixes must
  be reconciled by diff in the integration candidate; neither branch should
  overwrite the whole shared route.
- The local canonical ref is `0c43d0f3`, while the checked-out canonical path is
  currently on `claude/appeals-procedure-engine` at `d29ac03a`. The latter is not
  the canonical branch ref. The handoff's claim that the canonical checkout is
  at `d29ac03a` is therefore stale/mislabelled.
- The handoff labels `a57e2578` as the Claude branch HEAD, but the fetched branch
  and handoff commit are at `fa5584ce`. Use the actual ref SHA, not the stale
  value in the handoff table.
- Claude reports no migration. The pricing migration `a8f1d3c6e902` is based on
  booking-overlap migration `7e3a9c5d1b2f`. The candidate must retain both
  parents and have one Alembic head after reconciliation.

## Integration sequence

1. Start from Codex PR #104 head `06b38e17`, which includes the local canonical
   commits through `0c43d0f3`; do not reconstruct from remote canonical `0459f37c`
   and lose those commits.
2. Selectively apply the pricing schema, repository, migration, tests, frontend
   quote contract, and source audit from the pricing branch.
3. Reconcile Claude's shared forecast schema, temporal training correction and
   forecast endpoint by file-level diff. Preserve Search V2 candidate ETA and
   tariff orchestration.
4. Keep the production release gate closed; run the complete suites and fresh
   migration checks on the exact local candidate commit.
5. Obtain independent review and owner approval before merge or activation.

## Required decisions and remaining evidence

- Confirm whether to integrate the research-only baseline/registry/shadow code
  now or defer it until its persistence and shadow pipeline are implemented.
- Resolve PR #104's latest exact-head CI. At review time GitHub reported no
  checks for current head `06b38e17`; PR #104 also has no recorded independent
  approval.
- Pricing evidence currently supports zero verified and calculable real tariffs.
  The candidate can expose provenance and abstain safely, but cannot demonstrate
  an exact real parking charge.
- No merge, deployment, port-5199 restart or production model activation was
  performed.
