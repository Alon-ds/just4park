# Appeals branch reconciliation

Audit date: 2026-12-08. Baseline: `devloper` `5e075db2806df2defbee067211ac68be2a6e50e6`.

## Local branch evidence

`devloper` matches `origin/devloper` at the observed SHA. The checked-out historical `integration/canonical-5199` ref is `b0b0a32facedbf139f83518f2ce04d85e24a7616`. `main` is historical. `main1` is a local branch, while the remote stable branch name is `main-1`; its remote SHA was `6bfd9c1a439377e1542ee6fa263ef6173700e2b8`. No branches were changed, merged, cherry-picked, pushed, or deleted.

Relevant remote-tracking branches visible locally include:

| Branch | Observed tip | Capability indicated by history/name | Present in devloper? |
|---|---|---|---|
| `origin/feat/appeals-all-fields-ui` | `07d4f4e` | all extracted fields UI test | Current UI has eleven fields; exact commit reconciliation not completed |
| `origin/feat/appeals-upload-deduplication` | `3e5b862` | upload deduplication | Current service checks content hash and ticket uniqueness; exact PR status not inspected |
| `origin/fix/appeal-extraction-retry` | `395e198` | retry extraction | Current API exposes retry extraction; branch commit already appears in history |
| `origin/claude/appeals-epic2-remediation` | `52d1987` | classification/legal remediation | Current `devloper` contains only general authority/ground rules; detailed feature parity not confirmed |
| `origin/claude/appeals-epic2` | `5efbe04` | Epic 2 architecture documentation | Not reconciled file-by-file |
| `origin/claude/appeals-procedure-engine` | `b4a93a9` | procedure engine | Current local source does not show the enhanced procedure classifier |
| `origin/codex/appeals-canonical-reconciliation-20261207` | `57aec19` | intake and deadlines reconciliation | Current source includes prior general deadline work; its full diff is not verified against baseline |
| `origin/codex/appeals-bedrock-smoke` | `076b3dc` | Bedrock smoke diagnostics | Current repo contains an opt-in check script/docs; parity not fully checked |
| `origin/codex/appeals-real-e2e-reconciled` | `5fe336b` | real extraction checks separated from offline CI | Existing real smoke tests skip without credentials/fixture; exact branch delta not checked |
| `origin/codex/appeals-upload-ui-test` | `763b0e4` | eleven field upload assertions | Existing frontend and backend represent eleven fields; current end-to-end verification not run |

`git log --all -- services/appeals_service` also shows implementation history from `a7f94f0`, `916a7ee`, secure Bedrock work (`56d5dbf`, `b0ff8cd`), opt-in extraction (`b5c07a9`), and deadline reconciliation (`57aec19`). These historical commits are not proof that all current acceptance criteria pass.

## Requested historical PRs and live GitHub check (2026-12-09)

Read through GitHub API using the connected GitHub tool. All requested PRs were inspected, and the first 100 PRs page was read for additional Appeals items.

| PR | Current state | Head → base | Relevance |
|---|---|---|---|
| #79 | Open | `codex/remove-sensitive-ocr-fixture` → `codex/integration-merge-readiness` | OCR fixture cleanup, not a current Appeals implementation PR |
| #96 | Closed, merged 2026-12-07 | `integration/canonical-5199` → `main` | Historical canonical integration; target branch is historical under current owner policy |
| #101 | Open | `codex/canonical-ci-format-fix` → `integration/canonical-5199` | async DB fixture loop scope |
| #102 | Closed, merged 2026-12-08 | `integration/canonical-5199` → `main` | routing auth, not Appeals |
| #103 | Open | `claude/appeals-epic2-remediation` → `integration/canonical-5199` | Appeals classification pipeline; not merged into `devloper` |
| #105 | Open | `codex/appeals-canonical-reconciliation-20261207` → `integration/canonical-5199` | Appeals intake/deadline reconciliation; not merged into `devloper` |
| #109 | Open | `claude/runtime-manager` → `integration/canonical-5199` | runtime manager; historical base |
| #112 | Open | `claude/canonical-aws-routing-release-gate` → `integration/canonical-5199` | runtime gate; historical base |

At the GitHub check read, local HEAD and remote `devloper` both resolved to `f071c1f1194155015123ad2acb621210c0a6268f`, with 0/0 divergence. Exact-head GitHub check runs reported failures in `Amplify Gen 3: just4park (preview)`, `Frontend`, `Test`, `Typecheck`, and `Lint`; `Frontend Search V2 E2E` was in progress at read time. `Real Anthropic agent evaluation` was skipped. This failure status is from that remote exact head and is not evidence about subsequent commits or the uncommitted Appeals diff. At the latest local check, HEAD is `bf011c12b7ac8a2831661893d39df0cc8822b0d1`, two owner-created commits ahead of `origin/devloper` (`f071c1f`).

Issue #59 is open and says it is the shared mutable ledger, with per-task ownership and checkpoint comments. No issue comment or PR mutation was made by this sprint.

## Capability status snapshot

| Capability | Current baseline evidence | Status |
|---|---|---|
| Upload and encrypted storage | `storage.py`, API upload path, tests | Implemented; runtime not verified |
| Eleven-field extraction and correction | extraction service, schema, UI | Implemented; benchmark absent |
| Leading-zero preservation | ticket number is string; prompt requires preservation | Likely implemented, regression coverage incomplete |
| Deterministic draft and citations | static rules/template builder | Implemented, but sources are explicitly sample guidance |
| Deadline procedure | fixed 90 days from violation date | Present but legally unverified; must not be treated as production rule |
| User-controlled autofill | only local Playwright/package flow; manual final submit | Implemented in code; current official form compatibility unverified |
| Bedrock reliability | expired-token one-time retry; offline smoke tests | Partial; credentials, throttling, timeout, response schema and model support unverified |
| Full legal classification engine | separate current classifier not evident in `devloper` source | Gap pending historical diff reconciliation |

No automatic cherry-pick recommended. Compare each candidate diff with current `devloper` and use the owner-designated coordination issue before assigning integration work.
