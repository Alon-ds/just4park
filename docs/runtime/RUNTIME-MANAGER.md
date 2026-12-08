# Just4Park permanent local runtime manager

Status: implemented on `claude/runtime-manager`, PR into
`integration/canonical-5199`. Owner approval required before activation on
port 5199.

## 1. Problem (Phase 1 root cause)

The website at `http://127.0.0.1:5199/` repeatedly needed manual Vite
restarts. Investigation on 2026-12-08 (read-only) found:

- **Backend port-offset mismatch is the leading cause.** `frontend/vite.config.ts`
  proxies `/api/*` to `basePort + J4P_BACKEND_PORT_OFFSET`. The healthy,
  isolated canonical services run on **18101-18106** (offset **10100**). A
  plain `npm run dev` restart defaults the offset to **0**, repointing the
  site at the stale `8001-8006` "recovered" containers (wired to the
  historical DB), which `docs/audits/canonical-runtime-cutover-2026-12-08.md`
  explicitly says not to use. Empirically the live proxy reaches 18101-18106
  (e.g. `/api/cv` returns 200 while `:8006` is down), confirming 10100 is the
  correct canonical value.
- **Process sprawl.** ~40 worktrees exist; a second Vite preview runs on 5200
  from `just4park-main-5200`; multiple overlapping backend stacks were found
  (`j4p-canonical-*-v45` on 18101-18106 plus older `just4park-recovered-*` on
  8001-8006). Ad-hoc restarts picked the wrong one.
- **No supervision.** Nothing restarted a crashed or hung Vite, and the GIS
  poller LaunchAgent was not loaded (log ~34h stale at inspection).

The fix is a deterministic, supervised, single-owner runtime with a pinned
offset and a branch guard.

## 2. Architecture (Phase 2)

| File | Role |
|------|------|
| `runtime.conf.example` | Documented defaults; copy to `runtime.conf` (git-ignored) per machine. Every value is overridable by a `J4P_RT_*` env var. |
| `lib.sh` | Shared library: config loading, logging, atomic ownership-aware lock, process discovery + ownership proof, git verification, health helpers. |
| `supervise.sh` | The single long-running managed unit. Verifies branch, launches Vite with the pinned offset, restarts on crash with a loop guard, probes health and restarts a hung child, and on SIGTERM stops only its own child. |
| `start.sh` / `stop.sh` / `restart.sh` | Ownership-aware control. Delegate to launchd when installed, else nohup. |
| `status.sh` | Read-only snapshot: supervisor, website, branch, offset, stale-revision. |
| `doctor.sh` | Health monitor + safe `--recover`. |
| `install-launchagent.sh` | Installs two user LaunchAgents: the supervisor (KeepAlive + throttle) and a periodic `doctor --recover` monitor. |

**Ownership model.** The manager records its supervisor PID and re-verifies the
process command line references our worktree before ever signalling it. A
process is treated as "ours" on the port only if its working directory is our
worktree's `frontend/`. Anything else is **foreign** and never touched - the
manager refuses and reports instead.

**Configurability (per owner directive).** Worktree, expected branch, frontend
port/host and backend offset are all config/env driven, so the same tooling can
later manage `main` on the permanent serving port without a rewrite.

## 3. Health monitoring (Phase 3)

`doctor.sh` runs only cheap, local checks (no paid AWS routing):

- Frontend on the canonical port.
- Each backend **through the live proxy** (`/api/<svc>/health`) - the real user
  path; auth-gated `401/403` counts as reachable.
- PostgreSQL reachability (TCP probe only; never reset).
- Auth path reachability (`/api/users/auth/me`, no credentials, no session).
- AWS routing key file presence + expiry metadata (read-only; no API calls).
- GIS freshness (poller log mtime vs threshold).
- Stale source revision (serving SHA vs current worktree SHA).
- Conflicting/duplicate Vite processes and foreign port holders.

Exit code = number of failed checks, so it composes with monitors.

## 4. Automatic recovery (Phase 4)

- A crashed **managed** frontend is relaunched by the supervisor; a hung one
  (alive but not serving after N probes) is restarted.
- The restart-loop guard enters a cooldown after too many restarts in a window.
- The launchd monitor runs `doctor --recover --quiet` on an interval as a
  safety net.
- Recovery acts **only** on the managed frontend. Unhealthy backends are
  **reported, never auto-restarted**. The manager never resets Postgres,
  deletes Docker volumes or regenerates AWS credentials, and never terminates a
  foreign process.

## 5. Agent isolation (Phase 5)

- Port 5199 and the canonical worktree belong to the **managed** runtime only.
- Claude and Codex each work in their own worktree on their own preview port
  (e.g. 5200, 5319). The manager's branch guard + foreign-process refusal mean
  an agent's preview can never silently seize 5199.
- Taking over 5199, or rebuilding the permanent backend from a feature branch,
  requires a coordinated handoff recorded on issue #59 - it is never automatic.

## 6. Acceptance tests (Phase 6)

`tests/runtime/run_acceptance.sh` (sandboxed; wrapped by
`tests/runtime/test_runtime_manager.py` for CI) automates the safely
automatable cases:

| # | Spec case | Coverage |
|---|-----------|----------|
| 1 | Config/env precedence | automated |
| 2 | Branch mismatch (11) | automated (verify_branch) |
| 3 | Ownership / no killing unrelated (3) | automated (is_managed_supervisor, foreign-holder refusal) |
| 4 | Duplicate startup (2) | automated (idempotent start; lock) |
| 5 | Port conflict (3) | automated (foreign holder left alive) |
| 6 | Restart loop prevention | automated (loop guard) |
| 7 | Stale frontend (10) | automated (started-SHA vs current) |
| 8 | Health helpers | automated (tcp/http) |

Cases that are inherently manual or destructive are documented procedures, run
only with owner approval and never in CI:

| Spec case | Procedure (summary) |
|-----------|---------------------|
| Frontend termination + auto recovery (1) | `kill` the managed child; the supervisor relaunches within the health interval; verify with `status.sh`. |
| Terminal closure (4) | Start via nohup/launchd, close the terminal, confirm 5199 still serves. |
| Login after Mac restart (5) | With LaunchAgents installed, reboot; confirm 5199 serves at login and `/auth/me` responds. |
| Docker unavailable (6) | Stop Docker; `doctor.sh` reports backends unhealthy; frontend stays up; nothing destructive runs. |
| Backend unavailable (7) | Stop one service; `doctor.sh` flags it; it is **not** auto-restarted. |
| AWS CLI expired, key valid (8) | `doctor.sh` reports key-file present; makes no paid call. |
| GIS timeout (9) | `doctor.sh` warns on stale poller log. |
| Frontend/backend version mismatch (12) | `doctor.sh` stale-revision warning. |
| Authenticated driving ETA (13) | Manual: real-browser login + routed ETA on 5199. Not in CI (would make paid AWS routing calls). |
| Pedestrian routing (14) | Manual, as above. |
| Full parking search (15) | Manual real-browser search against 5199. |

## 7. Rollback and recovery

- Rollback baseline recorded in `docs/audits/runtime-manager-phase1-2026-12-08.md`.
- This change adds only new files plus additive policy docs; it does not modify
  application runtime behavior, so reverting the merge fully restores the prior
  state.
- The previous working frontend (the existing canonical worktree Vite) is left
  running and untouched until the owner approves a coordinated activation.
- Activation = `install-launchagent.sh` after a coordinated handoff; to roll
  back, `install-launchagent.sh uninstall` and restart the previous Vite with
  the documented command.
