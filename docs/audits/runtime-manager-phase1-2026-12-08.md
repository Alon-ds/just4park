# Runtime manager - Phase 1 investigation and rollback baseline

Date: 2026-12-08 (UTC). All findings below are from read-only inspection; no
process, worktree, database, volume or credential was modified.

## Rollback baseline

- Canonical serving branch: `integration/canonical-5199`.
- Branch tip at branch creation: `b0b0a32f` ("feat: add monthly package type
  and related validation logic"); this PR's branch `claude/runtime-manager` is
  based on it. Prior tip observed earlier in the session was `964a7023`.
- Live website: `http://127.0.0.1:5199/` served by Vite (pid 14379, parent
  14367 `npm run dev ... --port 5199 --strictPort --force`), cwd
  `/Users/alon/Desktop/just4park-canonical-integration-20261207/frontend`.
  HTTP 200.
- Previous working frontend is LEFT RUNNING; activation of the managed runtime
  is gated on owner approval and a coordinated handoff.

## Findings

1. **Backend port-offset mismatch (leading cause).** `vite.config.ts` proxies
   `/api/*` to `basePort + J4P_BACKEND_PORT_OFFSET`. Healthy isolated canonical
   services are on **18101-18106** (offset **10100**); a plain `npm run dev`
   defaults offset to **0** -> the stale `8001-8006` "recovered"/historical
   stack. Live proxy evidence (via `doctor.sh`): `/api/cv/health` returns 200
   while direct `:8006` is down, i.e. the live proxy reaches 18106 -> offset
   10100 is the correct canonical value.
2. **Process sprawl.** ~40 git worktrees. A second Vite preview on 5200 from
   `just4park-main-5200`. Overlapping backend stacks: `j4p-canonical-*-v45`
   (18101-18106) and older `just4park-recovered-*` (8001-8006), plus a stray
   `host-runtime` cv-edge on 8006.
3. **No supervision / recovery.** No process restarted a crashed or hung Vite.
4. **AI/assistant backend degraded now.** `doctor.sh` reports
   `/api/assistant/health` -> HTTP 500 through the live proxy. Flagged for the
   AI-service owner; out of scope for this PR (no AI/model changes).
5. **GIS data stale.** Poller log ~34h old at inspection; its LaunchAgent is
   not loaded (consistent with prior #59 notes).

## Live verification of the new tooling (read-only)

`scripts/runtime/status.sh` and `scripts/runtime/doctor.sh` were run against the
live system without `--recover`. They correctly reported the site UP, the
AI-service 500, the stale GIS log, and the expected branch - without disturbing
the running Vite.
