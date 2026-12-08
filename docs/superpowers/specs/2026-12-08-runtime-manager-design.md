# Design: permanent local runtime manager

Date: 2026-12-08. Owner directive (this session) authorizes implementation and
sets the branch policy; see CLAUDE.md / AGENTS.md "Local runtime branch policy".

## Intent and why

The website at `http://127.0.0.1:5199/` kept needing manual Vite restarts. The
owner wants it to stay up reliably, recover automatically, and every validated
change to reach the active site through an approved PR into
`integration/canonical-5199` (the current serving branch), with `main` as the
eventual permanent serving branch.

## Goals

- One canonical, supervised frontend on 5199 that survives crashes, hangs,
  terminal closure and reboot.
- Deterministic backend wiring (pinned `J4P_BACKEND_PORT_OFFSET`).
- Cheap local health monitoring and safe auto-recovery.
- Configurable worktree/branch/port so the tooling can move to `main` later.

## Non-goals / anti-goals

- No fixing of backend services here (the AI-service 500 is reported, not
  fixed). No AI/model, CV or weather changes.
- Never reset Postgres, delete volumes, regenerate AWS credentials, or make
  paid AWS routing calls in health checks.
- Never terminate a process the manager did not start; never auto-merge,
  pull, reset or force-push.

## Constraints

- macOS, bash 3.2, launchd. Read-only toward git/Docker/DB/credentials.
- Must not disturb the already-running site until a coordinated, owner-approved
  activation.

## Approaches considered

1. **launchd `KeepAlive` directly on `npm run dev`.** Simplest, but cannot pin
   the offset safely, cannot verify the branch, hot-loops on a broken build,
   and launchd would "own" a process that also answers to ad-hoc restarts -
   no single owner. Rejected.
2. **A Python supervisor/daemon.** More testable, but adds a runtime dependency
   and process model heavier than needed for "keep one Vite alive", and the
   existing repo convention for local ops is shell + `.plist`. Rejected for the
   core loop; Python is used only for the CI test wrapper.
3. **Chosen: a shell supervisor (`supervise.sh`) as the single managed unit,**
   driven by small ownership-aware control scripts, with launchd for
   boot/restart and a periodic `doctor` monitor. Matches repo conventions
   (`scripts/*.sh`, `scripts/com.just4park.*.plist`), gives one provable owner,
   and keeps all git/DB/credential interaction read-only.

## Key decisions

- **Default offset = 10100**, not the spec's literal `0`. Live evidence shows
  the healthy isolated services are on 18101-18106 and offset 0 reaches the
  stale historical stack. Offset is a single configurable line; the deviation
  is documented loudly and confirmed with the owner at activation.
- **Ownership = pid file + command-line re-verification + worktree-cwd match.**
  This is what makes "never kill unrelated processes" true in practice.
- **New worktree for the branch** (`just4park-runtime-manager`) so the dirty,
  live-serving canonical worktree is never touched.

## Left to the builder / activation

- Owner-approved coordinated handoff before `install-launchagent.sh` activates
  the managed runtime on 5199.
- Later promotion to `main` as the permanent serving branch (config change
  only).
