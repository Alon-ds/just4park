# Proposal: align CLAUDE.md / AGENTS.md with the real branch setup

Status: proposal only. Nothing in CLAUDE.md or AGENTS.md has been changed.

## What the repository actually looks like (GitHub, read-only check)

| | `main1` | `main-1` |
|---|---|---|
| Default branch | yes | no |
| Protected | yes (review required, applies to admins, no force-push) | no |
| Tip | `58f14bc` (PR #120) | `c3e66e7` (PR #119) |
| Content | identical to `main-1` | identical to `main1` |

Flow in practice: `devloper` -> `main-1` (PR #119) -> `main1` (PR #120).
Seven PRs are still open against `main1`.

## Where the docs disagree with that

- `CLAUDE.md` line 7 and `AGENTS.md` lines 5-6 call `main1` "historical; do not push, merge or deploy from it".
  The only protected branch and the default branch is `main1`, and PR #120 merged into it.
- `cd.yml` deploys only from `main-1`.

## Option A: `main-1` stays the release branch (docs stay, GitHub changes)

Owner action on GitHub, not in the repo:
1. Protect `main-1` like `main1` (review, enforce for admins, no force-push, required CI).
2. Make `main-1` the default branch.
3. Decide what happens to the seven open PRs targeting `main1` (retarget or close).

Doc change: one clarifying sentence in `CLAUDE.md`:

> `main1` is kept only as a historical mirror of `main-1`; never open PRs against it.

## Option B: `main1` becomes the release branch (GitHub stays, docs and CD change)

Replace line 7 of `CLAUDE.md` with:

> The stable release branch and promotion target is `main1`, which is protected and is the
> default branch. Release PRs target `main1` from `devloper`. `main-1` is a staging branch
> only. Do not merge to `main1` or deploy without owner approval.

Matching edits:
- `AGENTS.md` lines 5, 6, 12, 21: swap `main-1` for `main1` and remove "`main1` is historical".
- `.github/workflows/cd.yml`: deploy gate from `main-1` to `main1`.
- `ci.yml` and `integration-verification.yml`: check the branch triggers.
- `docs/deployment.md`, `docs/aws-setup.md`, `docs/engineering/WORKFLOW.md`: update names.

## Unverified

- Whether the seven open PRs are still wanted.
- Why `gh api branches/main` returns the `main1` commit although `origin/main` is not a branch here.
- Which branch the EC2 variable and secrets are tied to.

## Recommendation

Decide first which branch is the release branch. Until then keep the docs as they are:
the rules in them are stricter, not looser, than what GitHub enforces.
