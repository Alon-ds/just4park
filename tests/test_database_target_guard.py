import subprocess
from dataclasses import replace

import pytest


def _development_target(**changes):
    from scripts.db.database_target_guard import ComposeTarget, MigrationTarget

    values = MigrationTarget(
        environment="development",
        url_host="localhost",
        url_port=5433,
        url_database="just4park",
        url_username="postgres",
        database_name="just4park",
        database_user="postgres",
        server_address="172.24.0.2",
        server_port=5432,
        git_revision="abc1234",
        schema_revision="b7c9d1e4f602",
        known_schema_revisions=frozenset({"b7c9d1e4f602"}),
        compose=ComposeTarget(
            project="just4park",
            working_dir="/workspace/just4park",
            service="postgres",
            container_name="just4park-postgres-1",
            source_revision="abc1234",
            network_addresses=("172.24.0.2",),
            published_endpoints=(("127.0.0.1", 5433, 5432),),
        ),
        git_branch="devloper",
    )
    return replace(values, **changes)


def test_migration_guard_accepts_exact_active_development_target() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    validate_migration_target(
        _development_target(), repository_root="/workspace/just4park", expected_revision="abc1234"
    )


def test_rds_cutover_guard_requires_exact_snapshot_and_identity(monkeypatch) -> None:
    from scripts.db.database_target_guard import validate_migration_target

    target = _development_target(
        environment="rds_cutover",
        url_host="just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com",
        url_port=5432,
        url_username="j4p_admin",
        database_user="j4p_admin",
        database_owner="j4p_admin",
        schema_revision="c2d3e4f5a601",
        known_schema_revisions=frozenset({"c2d3e4f5a601"}),
        compose=None,
    )
    monkeypatch.setenv(
        "JUST4PARK_RDS_CUTOVER_SNAPSHOT_ID", "just4park-dev-pre-final-cutover-20261210-1127"
    )
    validate_migration_target(
        target, repository_root="/workspace/just4park", expected_revision="abc1234"
    )
    for change in (
        {"url_host": "other.rds.amazonaws.com"},
        {"database_user": "just4park_app"},
        {"git_branch": "main-1"},
        {"schema_revision": "f5a601b2c3d4"},
    ):
        with pytest.raises(ValueError):
            validate_migration_target(
                replace(target, **change),
                repository_root="/workspace/just4park",
                expected_revision="abc1234",
            )
    monkeypatch.delenv("JUST4PARK_RDS_CUTOVER_SNAPSHOT_ID")
    with pytest.raises(ValueError, match="RDS cutover"):
        validate_migration_target(
            target, repository_root="/workspace/just4park", expected_revision="abc1234"
        )


def test_migration_guard_accepts_revision_neutral_active_postgres_image() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    target = _development_target(compose=replace(_development_target().compose, source_revision=""))
    validate_migration_target(
        target, repository_root="/workspace/just4park", expected_revision="abc1234"
    )


def test_migration_guard_rejects_historical_database_target() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    target = _development_target(
        compose=replace(_development_target().compose, project="just4park-recovered")
    )
    try:
        validate_migration_target(
            target, repository_root="/workspace/just4park", expected_revision="abc1234"
        )
    except ValueError as exc:
        assert "Compose project" in str(exc)
    else:
        raise AssertionError("historical Compose project must be rejected")


def test_migration_guard_rejects_wrong_compose_working_directory() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    target = _development_target(
        compose=replace(_development_target().compose, working_dir="/Users/alon/Desktop/old")
    )
    try:
        validate_migration_target(
            target, repository_root="/workspace/just4park", expected_revision="abc1234"
        )
    except ValueError as exc:
        assert "working directory" in str(exc)
    else:
        raise AssertionError("wrong Compose checkout must be rejected")


def test_migration_guard_rejects_wrong_database_endpoint_and_identity() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    target = _development_target(url_port=55439)
    try:
        validate_migration_target(
            target, repository_root="/workspace/just4park", expected_revision="abc1234"
        )
    except ValueError as exc:
        assert "endpoint" in str(exc)
    else:
        raise AssertionError("unapproved server address must be rejected")

    target = _development_target(database_name="just4park-recovered")
    try:
        validate_migration_target(
            target, repository_root="/workspace/just4park", expected_revision="abc1234"
        )
    except ValueError as exc:
        assert "database" in str(exc)
    else:
        raise AssertionError("historical database name must be rejected")


def test_migration_guard_rejects_source_revision_mismatch() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    target = _development_target(
        compose=replace(_development_target().compose, source_revision="old1234")
    )
    try:
        validate_migration_target(
            target, repository_root="/workspace/just4park", expected_revision="abc1234"
        )
    except ValueError as exc:
        assert "revision" in str(exc)
    else:
        raise AssertionError("migration from a stale Compose image must be rejected")


def test_migration_guard_rejects_non_development_branch() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    try:
        validate_migration_target(
            _development_target(git_branch="main-1"),
            repository_root="/workspace/just4park",
            expected_revision="abc1234",
        )
    except ValueError as exc:
        assert "branch devloper" in str(exc)
    else:
        raise AssertionError("development migrations must reject stable and historical branches")


def test_migration_guard_rejects_unknown_schema_revision() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    target = _development_target(schema_revision="deadbeef0000")
    try:
        validate_migration_target(
            target, repository_root="/workspace/just4park", expected_revision="abc1234"
        )
    except ValueError as exc:
        assert "schema revision" in str(exc)
    else:
        raise AssertionError("unknown existing database revision must be rejected")


def test_migration_guard_accepts_only_the_isolated_ci_test_database() -> None:
    from scripts.db.database_target_guard import MigrationTarget, validate_migration_target

    target = MigrationTarget(
        environment="ci",
        url_host="localhost",
        url_port=5432,
        url_database="just4park_test",
        url_username="just4park_test_runner",
        database_name="just4park_test",
        database_user="just4park_test_runner",
        server_address="172.18.0.2",
        server_port=5432,
        git_revision="abc1234",
        schema_revision=None,
        known_schema_revisions=frozenset({"b7c9d1e4f602"}),
        compose=None,
        database_owner="just4park_test_runner",
    )
    validate_migration_target(
        target,
        repository_root="/workspace/just4park",
        expected_revision="abc1234",
        ci=True,
    )

    try:
        validate_migration_target(
            _development_target(),
            repository_root="/workspace/just4park",
            expected_revision="abc1234",
            ci=True,
        )
    except ValueError as exc:
        assert "environment classification" in str(exc)
    else:
        raise AssertionError("CI migrations must reject the development database")


def test_ci_candidate_image_uses_embedded_source_revision_without_git(
    monkeypatch,
) -> None:
    from scripts.db import database_target_guard

    def missing_git(*args, **kwargs):
        raise subprocess.CalledProcessError(128, args[0], stderr="not a git repository")

    monkeypatch.setattr(database_target_guard.subprocess, "run", missing_git)
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("JUST4PARK_SOURCE_REVISION", "abc1234-dirty")
    assert database_target_guard.expected_source_revision("/app") == "abc1234-dirty"


def test_non_ci_migration_guard_does_not_trust_embedded_revision_without_git(
    monkeypatch,
) -> None:
    from scripts.db import database_target_guard

    def missing_git(*args, **kwargs):
        raise subprocess.CalledProcessError(128, args[0], stderr="not a git repository")

    monkeypatch.setattr(database_target_guard.subprocess, "run", missing_git)
    monkeypatch.setenv("CI", "false")
    monkeypatch.setenv("JUST4PARK_SOURCE_REVISION", "abc1234-dirty")
    try:
        database_target_guard.expected_source_revision("/app")
    except ValueError as exc:
        assert "cannot verify" in str(exc)
    else:
        raise AssertionError("non-CI migrations must require a verifiable Git checkout")


def _public_parking_rehearsal_target(**changes):
    from scripts.db.database_target_guard import ComposeTarget, MigrationTarget

    target = MigrationTarget(
        environment="migration_rehearsal",
        url_host="127.0.0.1",
        url_port=55440,
        url_database="public_parking_sprint11_test",
        url_username="public_parking_sprint11_runner",
        database_name="public_parking_sprint11_test",
        database_user="public_parking_sprint11_runner",
        server_address="172.30.0.2",
        server_port=5432,
        git_revision="abc1234-dirty",
        schema_revision="b7c9d1e4f602",
        known_schema_revisions=frozenset({"b7c9d1e4f602"}),
        compose=ComposeTarget(
            project="just4park-sprint11-pricing",
            working_dir="/workspace/just4park",
            service="postgres",
            container_name="just4park-sprint11-pricing-postgres-1",
            source_revision="abc1234-dirty",
            network_addresses=("172.30.0.2",),
            published_endpoints=(("127.0.0.1", 55440, 5432),),
            volume_mounts=(
                ("volume", "/var/lib/postgresql/data", "just4park-sprint11-pricing-data"),
            ),
        ),
        git_branch="devloper",
        is_superuser=False,
        database_owner="public_parking_sprint11_runner",
    )
    return replace(target, **changes)


def test_migration_guard_accepts_only_isolated_pricing_rehearsal_target() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    validate_migration_target(
        _public_parking_rehearsal_target(),
        repository_root="/workspace/just4park",
        expected_revision="abc1234-dirty",
    )


def test_migration_guard_rejects_wrong_pricing_rehearsal_port_user_and_volume() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    for target in (
        _public_parking_rehearsal_target(url_port=55441),
        _public_parking_rehearsal_target(url_username="postgres"),
        _public_parking_rehearsal_target(
            compose=replace(
                _public_parking_rehearsal_target().compose,
                volume_mounts=(("volume", "/var/lib/postgresql/data", "just4park_pgdata"),),
            )
        ),
    ):
        try:
            validate_migration_target(
                target,
                repository_root="/workspace/just4park",
                expected_revision="abc1234-dirty",
            )
        except ValueError:
            continue
        raise AssertionError("migration rehearsal must reject a mismatched DB endpoint or volume")


def _rds_b14_rehearsal_target(**changes):
    from scripts.db.database_target_guard import ComposeTarget, MigrationTarget

    target = MigrationTarget(
        environment="rds_migration_rehearsal",
        url_host="127.0.0.1",
        url_port=55483,
        url_database="j4p_rds_rehearsal_b14",
        url_username="j4p_rds_rehearsal_runner",
        database_name="j4p_rds_rehearsal_b14",
        database_user="j4p_rds_rehearsal_runner",
        server_address="172.31.0.2",
        server_port=5432,
        git_revision="abc1234-dirty",
        schema_revision="c2d3e4f5a601",
        known_schema_revisions=frozenset({"c2d3e4f5a601"}),
        compose=ComposeTarget(
            project="just4park-rds-rehearsal-b14",
            working_dir="/workspace/just4park",
            service="postgres",
            container_name="just4park-rds-rehearsal-b14-postgres-1",
            source_revision="abc1234-dirty",
            network_addresses=("172.31.0.2",),
            published_endpoints=(("127.0.0.1", 55483, 5432),),
            volume_mounts=(
                ("volume", "/var/lib/postgresql/data", "just4park_rds_rehearsal_b14_data"),
            ),
        ),
        git_branch="devloper",
        is_superuser=False,
        database_owner="j4p_rds_rehearsal_runner",
    )
    return replace(target, **changes)


def test_migration_guard_accepts_only_isolated_b14_rds_rehearsal_target() -> None:
    from scripts.db.database_target_guard import (
        MIGRATION_DATABASE_ENVIRONMENTS,
        validate_migration_target,
    )

    assert "rds_migration_rehearsal" in MIGRATION_DATABASE_ENVIRONMENTS
    validate_migration_target(
        _rds_b14_rehearsal_target(),
        repository_root="/workspace/just4park",
        expected_revision="abc1234-dirty",
    )


def test_migration_guard_rejects_b14_rehearsal_identity_or_volume_mismatch() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    original = _rds_b14_rehearsal_target()
    for target in (
        _rds_b14_rehearsal_target(url_port=55440),
        _rds_b14_rehearsal_target(url_username="postgres"),
        _rds_b14_rehearsal_target(
            compose=replace(
                original.compose,
                volume_mounts=(("volume", "/var/lib/postgresql/data", "just4park_pgdata"),),
            )
        ),
    ):
        with pytest.raises(ValueError):
            validate_migration_target(
                target,
                repository_root="/workspace/just4park",
                expected_revision="abc1234-dirty",
            )


def test_destructive_test_guard_accepts_only_b14_integration_database() -> None:
    from scripts.db.database_target_guard import validate_test_target

    target = _rds_b14_rehearsal_target(
        url_database="j4p_rds_rehearsal_test_b14",
        database_name="j4p_rds_rehearsal_test_b14",
    )
    validate_test_target(
        target,
        repository_root="/workspace/just4park",
        approved_database="j4p_rds_rehearsal_test_b14",
    )


def test_compose_postgres_inspection_reads_loopback_binding_on_internal_network(
    monkeypatch,
) -> None:
    import json

    from scripts.db import database_target_guard

    record = {
        "Name": "/just4park-sprint11-pricing-postgres-1",
        "Config": {
            "Labels": {
                "com.docker.compose.project": "just4park-sprint11-pricing",
                "com.docker.compose.project.working_dir": "/workspace/just4park",
                "com.docker.compose.service": "postgres",
                "org.opencontainers.image.revision": "abc1234-dirty",
            }
        },
        "NetworkSettings": {
            "Networks": {"isolated": {"IPAddress": "192.168.144.2"}},
            "Ports": {"5432/tcp": None},
        },
        "HostConfig": {
            "Tmpfs": {},
            "PortBindings": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "55440"}]},
        },
        "Mounts": [
            {
                "Type": "volume",
                "Destination": "/var/lib/postgresql/data",
                "Name": "just4park-sprint11-pricing-data",
            }
        ],
    }

    def fake_run(*args, **kwargs):
        return type("Completed", (), {"stdout": json.dumps([record])})()

    monkeypatch.setattr(database_target_guard.subprocess, "run", fake_run)
    target = database_target_guard.inspect_compose_postgres("just4park-sprint11-pricing-postgres-1")
    assert target.published_endpoints == (("127.0.0.1", 55440, 5432),)
    assert target.volume_mounts == (
        ("volume", "/var/lib/postgresql/data", "just4park-sprint11-pricing-data"),
    )


def _local_test_target(**changes):
    from scripts.db.database_target_guard import ComposeTarget, MigrationTarget

    root = _development_target().compose
    target = MigrationTarget(
        environment="test",
        url_host="127.0.0.1",
        url_port=5433,
        url_database="just4park_test",
        url_username="j4p_test_runner",
        database_name="just4park_test",
        database_user="j4p_test_runner",
        server_address="172.24.0.2",
        server_port=5432,
        git_revision="abc1234",
        schema_revision=None,
        known_schema_revisions=frozenset({"b7c9d1e4f602"}),
        compose=ComposeTarget(
            project=root.project,
            working_dir=root.working_dir,
            service=root.service,
            container_name=root.container_name,
            source_revision=root.source_revision,
            network_addresses=root.network_addresses,
            published_endpoints=root.published_endpoints,
        ),
        is_superuser=False,
        database_owner="j4p_test_runner",
        git_branch="devloper",
    )
    return replace(target, **changes)


def test_destructive_test_guard_accepts_only_local_isolated_test_database() -> None:
    from scripts.db.database_target_guard import validate_test_target

    validate_test_target(
        _local_test_target(),
        repository_root="/workspace/just4park",
        approved_database="just4park_test",
    )


def test_destructive_test_guard_rejects_development_database() -> None:
    from scripts.db.database_target_guard import validate_test_target

    target = replace(
        _local_test_target(),
        url_database="just4park",
        database_name="just4park",
        url_username="postgres",
        database_user="postgres",
        database_owner="postgres",
    )
    try:
        validate_test_target(
            target,
            repository_root="/workspace/just4park",
            approved_database="just4park_test",
        )
    except ValueError as exc:
        assert "test database" in str(exc)
    else:
        raise AssertionError("development DB must be rejected for destructive tests")


def test_destructive_test_guard_rejects_non_development_branch() -> None:
    from scripts.db.database_target_guard import validate_test_target

    target = replace(_local_test_target(), git_branch="main-1")
    try:
        validate_test_target(
            target,
            repository_root="/workspace/just4park",
            approved_database="just4park_test",
        )
    except ValueError as exc:
        assert "branch devloper" in str(exc)
    else:
        raise AssertionError("destructive local tests must reject non-development branches")


def test_destructive_test_guard_rejects_historical_compose_project() -> None:
    from scripts.db.database_target_guard import validate_test_target

    target = _local_test_target(
        compose=replace(_development_target().compose, project="just4park-recovered")
    )
    try:
        validate_test_target(
            target,
            repository_root="/workspace/just4park",
            approved_database="just4park_test",
        )
    except ValueError as exc:
        assert "Compose project" in str(exc)
    else:
        raise AssertionError("historical Compose target must be rejected for destructive tests")


def test_destructive_test_guard_rejects_shared_superuser() -> None:
    from scripts.db.database_target_guard import validate_test_target

    target = replace(
        _local_test_target(),
        database_user="postgres",
        url_username="postgres",
        database_owner="postgres",
        is_superuser=True,
    )
    try:
        validate_test_target(
            target,
            repository_root="/workspace/just4park",
            approved_database="just4park_test",
        )
    except ValueError as exc:
        assert "non-superuser" in str(exc)
    else:
        raise AssertionError("superuser role must be rejected for destructive tests")


def _appeals_test_migration_target(**changes):
    from scripts.db.database_target_guard import ComposeTarget, MigrationTarget

    target = MigrationTarget(
        environment="appeals_test",
        url_host="127.0.0.1",
        url_port=55463,
        url_database="appeals_sprint02_test",
        url_username="appeals_sprint02_runner",
        database_name="appeals_sprint02_test",
        database_user="appeals_sprint02_runner",
        server_address="172.30.0.2",
        server_port=5432,
        git_revision="abc1234-dirty",
        schema_revision=None,
        known_schema_revisions=frozenset({"b7c9d1e4f602"}),
        compose=ComposeTarget(
            project="appeals-sprint02-test",
            working_dir="/workspace/just4park",
            service="postgres",
            container_name="appeals-sprint02-test-postgres-1",
            source_revision="abc1234-dirty",
            network_addresses=("172.30.0.2",),
            published_endpoints=(("127.0.0.1", 55463, 5432),),
            tmpfs_paths=("/var/lib/postgresql/data",),
        ),
        git_branch="devloper",
        is_superuser=False,
        database_owner="appeals_sprint02_runner",
    )
    return replace(target, **changes)


def test_appeals_migration_guard_accepts_only_the_isolated_tmpfs_database() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    validate_migration_target(
        _appeals_test_migration_target(),
        repository_root="/workspace/just4park",
        expected_revision="abc1234-dirty",
    )


def test_runtime_migration_rehearsal_profile_is_explicitly_guarded() -> None:
    from scripts.db.database_target_guard import (
        APPEALS_RUNTIME_MIGRATION_REHEARSAL,
        validate_migration_target,
    )

    project, database, username, container, port = APPEALS_RUNTIME_MIGRATION_REHEARSAL
    expected = "abc1234-dirty"
    target = _appeals_test_migration_target(
        url_port=port,
        url_database=database,
        url_username=username,
        database_name=database,
        database_user=username,
        database_owner=username,
        git_revision=expected,
        compose=replace(
            _appeals_test_migration_target().compose,
            project=project,
            container_name=container,
            source_revision=expected,
            published_endpoints=(("127.0.0.1", port, 5432),),
        ),
    )
    validate_migration_target(
        target, repository_root="/workspace/just4park", expected_revision=expected
    )


def test_appeals_migration_guard_rejects_wrong_project_branch_and_privileged_role() -> None:
    from scripts.db.database_target_guard import validate_migration_target

    compose = _appeals_test_migration_target().compose
    invalid_targets = (
        _appeals_test_migration_target(compose=replace(compose, project="just4park")),
        _appeals_test_migration_target(git_branch="main-1"),
        _appeals_test_migration_target(is_superuser=True),
        _appeals_test_migration_target(compose=replace(compose, tmpfs_paths=())),
    )
    for target in invalid_targets:
        try:
            validate_migration_target(
                target,
                repository_root="/workspace/just4park",
                expected_revision="abc1234-dirty",
            )
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe Appeals migration target must be rejected")


def test_known_alembic_merge_heads_are_allowed_but_unknown_heads_are_rejected() -> None:
    from scripts.db.database_target_guard import _validate_schema_revision

    target = _appeals_test_migration_target(
        schema_revision="c3d4e5f6a7b8,c4d5e6f7a8b9",
        known_schema_revisions=frozenset({"c3d4e5f6a7b8", "c4d5e6f7a8b9"}),
    )
    _validate_schema_revision(target)
    invalid = replace(target, schema_revision="c3d4e5f6a7b8,unrecognized")
    try:
        _validate_schema_revision(invalid)
    except ValueError as exc:
        assert "unknown schema revision" in str(exc)
    else:
        raise AssertionError("unknown members of multiple migration heads must be rejected")


def _rds_upgrade_target(**changes):
    from scripts.db.database_target_guard import SnapshotAttestation

    target = _development_target(
        environment="rds_schema_upgrade",
        url_host="just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com",
        url_port=5432,
        url_username="j4p_admin",
        database_user="j4p_admin",
        database_owner="j4p_admin",
        schema_revision="f5a601b2c3d4",
        destination_revision="c3d4e5f60718",
        known_schema_revisions=frozenset(
            {"f5a601b2c3d4", "b16c0ffee001", "b17c0ffee002", "c3d4e5f60718"}
        ),
        compose=None,
        snapshot=SnapshotAttestation(
            snapshot_id="just4park-dev-pre-booking-fix-20261216",
            instance_id="just4park-dev",
            status="available",
            percent_progress=100,
            snapshot_type="manual",
        ),
    )
    return replace(target, **changes)


def _validate(target, **kwargs):
    from scripts.db.database_target_guard import validate_migration_target

    validate_migration_target(
        target, repository_root="/workspace/just4park", expected_revision="abc1234", **kwargs
    )


def test_rds_schema_upgrade_accepts_only_exact_transition(monkeypatch) -> None:
    monkeypatch.setenv(
        "JUST4PARK_RDS_UPGRADE_SNAPSHOT_ID", "just4park-dev-pre-booking-fix-20261216"
    )
    _validate(_rds_upgrade_target())


@pytest.mark.parametrize(
    "change",
    [
        {"url_host": "other.rds.amazonaws.com"},
        {"url_port": 5433},
        {"url_database": "just4park_test", "database_name": "just4park_test"},
        {"url_username": "just4park_app", "database_user": "just4park_app"},
        {"database_owner": "postgres"},
        {"git_branch": "main"},
        {"git_revision": "deadbee"},
        {"schema_revision": "c2d3e4f5a601"},
        {"schema_revision": "c3d4e5f60718"},
        {"schema_revision": None},
        {"destination_revision": "head"},
        {"destination_revision": "b17c0ffee002"},
        {"destination_revision": None},
    ],
)
def test_rds_schema_upgrade_rejects_identity_or_revision_drift(monkeypatch, change) -> None:
    monkeypatch.setenv(
        "JUST4PARK_RDS_UPGRADE_SNAPSHOT_ID", "just4park-dev-pre-booking-fix-20261216"
    )
    with pytest.raises(ValueError):
        _validate(_rds_upgrade_target(**change))


@pytest.mark.parametrize(
    "snapshot_change",
    [
        {"status": "creating"},
        {"percent_progress": 99},
        {"instance_id": "just4park-prod"},
        {"snapshot_id": "just4park-dev-pre-final-cutover-20261210-1127"},
        {"snapshot_type": "automated"},
    ],
)
def test_rds_schema_upgrade_requires_complete_manual_snapshot(monkeypatch, snapshot_change) -> None:
    monkeypatch.setenv(
        "JUST4PARK_RDS_UPGRADE_SNAPSHOT_ID", "just4park-dev-pre-booking-fix-20261216"
    )
    target = _rds_upgrade_target()
    with pytest.raises(ValueError, match="snapshot"):
        _validate(replace(target, snapshot=replace(target.snapshot, **snapshot_change)))
    with pytest.raises(ValueError, match="snapshot"):
        _validate(replace(target, snapshot=None))


def test_rds_schema_upgrade_requires_snapshot_env_and_rejects_ci(monkeypatch) -> None:
    with pytest.raises(ValueError):
        _validate(_rds_upgrade_target())
    monkeypatch.setenv("JUST4PARK_RDS_UPGRADE_SNAPSHOT_ID", "some-other-snapshot")
    with pytest.raises(ValueError):
        _validate(_rds_upgrade_target())
    monkeypatch.setenv(
        "JUST4PARK_RDS_UPGRADE_SNAPSHOT_ID", "just4park-dev-pre-booking-fix-20261216"
    )
    with pytest.raises(ValueError):
        _validate(_rds_upgrade_target(), ci=True)


def test_rds_cutover_profile_does_not_authorize_booking_group_upgrade(monkeypatch) -> None:
    monkeypatch.setenv(
        "JUST4PARK_RDS_CUTOVER_SNAPSHOT_ID", "just4park-dev-pre-final-cutover-20261210-1127"
    )
    with pytest.raises(ValueError, match="RDS cutover"):
        _validate(_rds_upgrade_target(environment="rds_cutover"))


def test_describe_rds_snapshot_reads_state_and_fails_closed() -> None:
    from scripts.db.database_target_guard import describe_rds_snapshot

    class Client:
        def describe_db_snapshots(self, DBSnapshotIdentifier):  # noqa: N803
            return {
                "DBSnapshots": [
                    {
                        "DBSnapshotIdentifier": DBSnapshotIdentifier,
                        "DBInstanceIdentifier": "just4park-dev",
                        "Status": "available",
                        "PercentProgress": 100,
                        "SnapshotType": "manual",
                    }
                ]
            }

    class Broken:
        def describe_db_snapshots(self, **_):
            raise RuntimeError("no credentials")

    result = describe_rds_snapshot(Client(), "just4park-dev-pre-booking-fix-20261216")
    assert result.status == "available" and result.percent_progress == 100
    with pytest.raises(ValueError, match="snapshot"):
        describe_rds_snapshot(Broken(), "x")
