# Just4Park permanent local runtime manager

Keeps the website serving at `http://127.0.0.1:5199/` without manual Vite
restarts. One canonical, supervised frontend; ownership-aware; read-only
toward git, Docker, Postgres, volumes and AWS credentials.

## Quick start

```bash
# 1. Configure for this machine (git-ignored copy).
cp scripts/runtime/runtime.conf.example scripts/runtime/runtime.conf
#    Edit runtime.conf: worktree path, expected branch, port, backend offset.

# 2. Start / inspect.
scripts/runtime/start.sh
scripts/runtime/status.sh
scripts/runtime/doctor.sh          # health report (read-only)
scripts/runtime/doctor.sh --recover # recover the managed frontend if down

# 3. Install auto-start + monitoring at login (macOS launchd).
scripts/runtime/install-launchagent.sh          # install + load
scripts/runtime/install-launchagent.sh uninstall

# Stop / restart (ownership-aware; never kills unrelated processes).
scripts/runtime/stop.sh
scripts/runtime/restart.sh
```

## What it guarantees

- **Single canonical frontend** on the configured port, launched with
  `--strictPort` and a **pinned** `J4P_BACKEND_PORT_OFFSET` (default `10100`,
  which reaches the isolated canonical services on `18101-18106`). A plain
  `npm run dev` defaults the offset to `0` and silently repoints the site at
  the stale `8001-8006` stack. The manager removes that foot-gun.
- **Branch verification** before start. It never checks out, pulls, merges or
  resets - if the worktree is on the wrong branch it refuses and tells you.
- **Ownership-aware control.** It only stops/restarts a process it started and
  can prove is its own. It never terminates a process merely for holding the
  port.
- **Automatic recovery** of a crashed or hung managed frontend, with a
  restart-loop guard so a broken build cannot hot-loop.
- **Cheap local health checks only** - never a paid AWS routing call.
- **Safe by omission:** never resets Postgres, deletes Docker volumes or
  regenerates AWS credentials.

See [../../docs/runtime/RUNTIME-MANAGER.md](../../docs/runtime/RUNTIME-MANAGER.md)
for the full design, health matrix, recovery policy, agent-isolation rules and
the acceptance-test matrix.

## Tests

```bash
bash tests/runtime/run_acceptance.sh         # sandboxed, safe, no live impact
uv run --extra dev pytest tests/runtime/     # same, via the CI gate
```
