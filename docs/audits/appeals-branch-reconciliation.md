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

## Requested historical PRs

The IDs #79, #96, #101, #102, #103, #105, #109, #112 and their merged/closed status, CI, review feedback, and exact changed files were not fetched. GitHub MCP tools were not available in the selected tool inventory, and remote branch tips alone cannot establish PR state. No claim of complete PR forensics is made.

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
