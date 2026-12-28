# scripts/ - operational and data tooling

Run from the repository root, as modules: `python -m scripts.<group>.<name>`.

| Folder | Purpose | Examples |
|---|---|---|
| `ml/` | Model training | `train_prediction_v1` (availability forecast artifact), `train_parking_spots` (per-spot occupancy classifier) |
| `data_import/` | Import tariffs, pricing policy, camera data | `import_pricing_policy_v2`, `import_gis_tariffs`, `fetch_cv_sample`, `import_parking_spots` |
| `seed/` | Demo and development data | `seed_lots`, `seed_demo`, `seed_host_demo`, `build_synthetic_weekend` |
| `appeals/` | Parking-appeal tooling | `appeal_autofill`, `municipal_forms`, `appeals_benchmark`, `check_appeals_bedrock`, `appeals-up.sh` |
| `db/` | Database safety and schema checks | `database_target_guard` (used by `alembic/env.py` and tests), `check_schema_compatibility` |
| `ci/` | CI helpers | `ci_verify_junit` |
| `ops/` | Runtime maintenance | `purge_appeal_files`, `prune_occupancy_snapshots`, `check_live_lots`, `gis_poller.sh` |

## Kept at the top level on purpose
These are referenced from outside the repository (Docker Compose, macOS LaunchAgents),
so their paths must not change:

- `poll_gis.py` - run by the `gis-poller` Compose service (`python -m scripts.poll_gis`).
- `refresh_aws_routing_credentials.py`, `aws_routing_credentials.py` - run every few minutes by the
  `com.just4park.routing-credentials` and `com.just4park.appeals-credentials` LaunchAgents.
- `aws_routing_up.sh`, `install_aws_routing_launch_agent.sh` - routing startup helpers.
- `dev_runtime.sh` - the documented `devloper` runtime control command (`docs/engineering/DEVLOPER-RUNTIME.md`).

`data/` holds sample input files.
