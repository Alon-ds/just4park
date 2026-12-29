"""Fail-closed identity checks for Alembic and destructive test database work."""

from __future__ import annotations

import ipaddress
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
MIGRATION_DATABASE_ENVIRONMENTS = frozenset(
    {
        "development",
        "ci",
        "appeals_test",
        "migration_rehearsal",
        "rds_migration_rehearsal",
        "rds_cutover",
        "rds_schema_upgrade",
    }
)
DEVELOPMENT_PROJECT = "just4park"
DEVELOPMENT_DATABASE = "just4park"
DEVELOPMENT_USER = "postgres"
TEST_DATABASE = "just4park_test"
TEST_USER = "j4p_test_runner"
CI_TEST_USER = "just4park_test_runner"
POSTGRES_CONTAINER = "just4park-postgres-1"
POSTGRES_SERVICE = "postgres"
APPEALS_TEST_PROJECT = "appeals-sprint02-test"
APPEALS_TEST_DATABASE = "appeals_sprint02_test"
APPEALS_TEST_USER = "appeals_sprint02_runner"
APPEALS_TEST_CONTAINER = "appeals-sprint02-test-postgres-1"
APPEALS_TEST_PORT = 55463
APPEALS_MIGRATION_TEST = (
    "appeals-sprint03-verify",
    "appeals_sprint03_verify",
    "appeals_sprint03_verify_runner",
    "appeals-sprint03-verify-postgres-1",
    55465,
)
APPEALS_MIGRATION_TEST_V2 = (
    "appeals-sprint03-verify-v2",
    "appeals_sprint03_verify_v2",
    "appeals_sprint03_verify_v2_runner",
    "appeals-sprint03-verify-v2-postgres-1",
    55466,
)
APPEALS_RUNTIME_MIGRATION_REHEARSAL = (
    "appeals-runtime-migration-rehearsal",
    "appeals_runtime_migration_rehearsal",
    "appeals_runtime_migration_runner",
    "appeals-runtime-migration-rehearsal-postgres-1",
    55475,
)
APPEALS_SERVICE_TEST = (
    "appeals-sprint03-verify-v2",
    "appeals_sprint03_service_test",
    "appeals_sprint03_service_test_runner",
    "appeals-sprint03-verify-v2-postgres-1",
    55466,
)
APPEALS_SPRINT05B_TEST = (
    "appeals-sprint05b-test",
    "appeals_sprint05b_migration",
    "appeals_sprint05b_migration_runner",
    "appeals-sprint05b-test-postgres-1",
    55476,
)
PUBLIC_PARKING_SPRINT11_REHEARSAL = (
    "just4park-sprint11-pricing",
    "public_parking_sprint11_test",
    "public_parking_sprint11_runner",
    "just4park-sprint11-pricing-postgres-1",
    55440,
    "just4park-sprint11-pricing-data",
)
RDS_B14_MIGRATION_REHEARSAL = (
    "just4park-rds-rehearsal-b14",
    "j4p_rds_rehearsal_b14",
    "j4p_rds_rehearsal_runner",
    "just4park-rds-rehearsal-b14-postgres-1",
    55483,
    "just4park_rds_rehearsal_b14_data",
)
RDS_B14_INTEGRATION_TEST = (
    "just4park-rds-rehearsal-b14",
    "j4p_rds_rehearsal_test_b14",
    "j4p_rds_rehearsal_runner",
    "just4park-rds-rehearsal-b14-postgres-1",
    55483,
    "just4park_rds_rehearsal_b14_data",
)
# Exact, single-use authorization for the booking calendar schema transition on
# the active RDS development instance. Every value is pinned; nothing is
# inferred from the environment except the snapshot attestation.
RDS_DEV_INSTANCE_ID = "just4park-dev"
RDS_DEV_HOST = "just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com"
RDS_ADMIN_USER = "j4p_admin"
RDS_BOOKING_GROUP_UPGRADE = {
    "source_revision": "f5a601b2c3d4",
    "destination_revision": "c3d4e5f60718",
    "snapshot_id": "just4park-dev-pre-booking-fix-20261216",
}
RDS_BOOKING_GROUP_SNAPSHOT_ENV = "JUST4PARK_RDS_UPGRADE_SNAPSHOT_ID"


@dataclass(frozen=True)
class SnapshotAttestation:
    """The facts about an RDS snapshot that must hold before a migration: its id, the instance it
    belongs to, its status, progress and type.
    """

    snapshot_id: str
    instance_id: str
    status: str
    percent_progress: int
    snapshot_type: str


def describe_rds_snapshot(client: Any, snapshot_id: str) -> SnapshotAttestation:
    """Read one RDS snapshot's state from the AWS API (read-only)."""
    try:
        record = client.describe_db_snapshots(DBSnapshotIdentifier=snapshot_id)["DBSnapshots"][0]
    except Exception as exc:  # noqa: BLE001 - any AWS failure must fail closed
        raise ValueError("cannot verify the pre-migration RDS snapshot") from exc
    return SnapshotAttestation(
        snapshot_id=str(record.get("DBSnapshotIdentifier", "")),
        instance_id=str(record.get("DBInstanceIdentifier", "")),
        status=str(record.get("Status", "")),
        percent_progress=int(record.get("PercentProgress", 0) or 0),
        snapshot_type=str(record.get("SnapshotType", "")),
    )


def validate_snapshot_attestation(attestation: SnapshotAttestation | None) -> None:
    """Allow the migration only if the pre-migration RDS snapshot is the expected one: the right id
    and instance, available, 100% complete and taken manually. Otherwise raise ValueError.
    """
    expected = RDS_BOOKING_GROUP_UPGRADE["snapshot_id"]
    if (
        attestation is None
        or attestation.snapshot_id != expected
        or attestation.instance_id != RDS_DEV_INSTANCE_ID
        or attestation.status != "available"
        or attestation.percent_progress != 100
        or attestation.snapshot_type != "manual"
    ):
        raise ValueError("pre-migration RDS snapshot is not a complete manual snapshot")


RDS_B16_TIMESTAMP_REHEARSAL = (
    "just4park-rds-rehearsal-b16",
    "j4p_rds_rehearsal_b16",
    "j4p_rds_rehearsal_b16_runner",
    "just4park-rds-rehearsal-b16-postgres-1",
    55484,
    "just4park_rds_rehearsal_b16_data",
)


@dataclass(frozen=True)
class ComposeTarget:
    """The identity of the Docker Compose database container: project, folder, service, container
    name, source revision, network addresses, published ports, and its storage mounts.
    """

    project: str
    working_dir: str
    service: str
    container_name: str
    source_revision: str
    network_addresses: tuple[str, ...]
    published_endpoints: tuple[tuple[str, int, int], ...]
    tmpfs_paths: tuple[str, ...] = ()
    volume_mounts: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class MigrationTarget:
    """The identity of the database a migration or a destructive test would run on: the
    environment, the address and database in the URL, the database and user the connection
    really reached, the server, the git revision, the schema revision and the Compose identity.
    """

    environment: str
    url_host: str
    url_port: int | None
    url_database: str
    url_username: str
    database_name: str
    database_user: str
    server_address: str
    server_port: int
    git_revision: str
    schema_revision: str | None
    known_schema_revisions: frozenset[str]
    compose: ComposeTarget | None
    git_branch: str | None = None
    is_superuser: bool = False
    database_owner: str | None = None
    destination_revision: str | None = None
    snapshot: SnapshotAttestation | None = None


def expected_source_revision(repository_root: str | Path) -> str:
    """Return the runtime build label expected for the current checkout."""
    root = Path(repository_root).resolve()
    try:
        revision = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        image_revision = os.environ.get("JUST4PARK_SOURCE_REVISION")
        if os.environ.get("CI", "").lower() == "true" and image_revision:
            return image_revision
        raise ValueError("cannot verify the current Git revision") from exc
    return f"{revision}-dirty" if dirty else revision


def current_git_branch(repository_root: str | Path) -> str:
    """The current git branch of the repository. In CI, when git is unavailable, it falls back to
    the branch recorded in the image.
    """
    try:
        return subprocess.run(
            ["git", "-C", str(Path(repository_root).resolve()), "branch", "--show-current"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        image_branch = os.environ.get("JUST4PARK_SOURCE_BRANCH")
        if os.environ.get("CI", "").lower() == "true" and image_branch:
            return image_branch
        raise ValueError("cannot verify the current Git branch") from exc


def inspect_compose_postgres(container_name: str = POSTGRES_CONTAINER) -> ComposeTarget:
    """Read Docker labels and endpoint wiring for the requested PostgreSQL container."""
    try:
        output = subprocess.run(
            ["docker", "inspect", container_name],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        record = json.loads(output)[0]
    except (OSError, subprocess.CalledProcessError, IndexError, json.JSONDecodeError) as exc:
        raise ValueError("cannot verify the active Compose PostgreSQL container") from exc

    labels = record.get("Config", {}).get("Labels") or {}
    networks = record.get("NetworkSettings", {}).get("Networks") or {}
    ports = record.get("NetworkSettings", {}).get("Ports") or {}
    if not any(ports.values()):
        # Docker may omit published bindings from NetworkSettings.Ports on an
        # internal bridge network even when HostConfig retains the loopback
        # binding. Read the configured binding to validate that endpoint.
        ports = record.get("HostConfig", {}).get("PortBindings") or {}
    addresses = tuple(
        sorted(
            str(network["IPAddress"]) for network in networks.values() if network.get("IPAddress")
        )
    )
    published = tuple(
        sorted(
            (str(binding.get("HostIp", "")), int(binding["HostPort"]), int(port.split("/")[0]))
            for port, bindings in ports.items()
            if bindings
            for binding in bindings
        )
    )
    name = str(record.get("Name", "")).lstrip("/")
    return ComposeTarget(
        project=str(labels.get("com.docker.compose.project", "")),
        working_dir=str(labels.get("com.docker.compose.project.working_dir", "")),
        service=str(labels.get("com.docker.compose.service", "")),
        container_name=name,
        source_revision=str(labels.get("org.opencontainers.image.revision", "")),
        network_addresses=addresses,
        published_endpoints=published,
        tmpfs_paths=tuple(sorted((record.get("HostConfig", {}).get("Tmpfs") or {}).keys())),
        volume_mounts=tuple(
            sorted(
                (
                    str(mount.get("Type", "")),
                    str(mount.get("Destination", "")),
                    str(mount.get("Name", "")),
                )
                for mount in record.get("Mounts", [])
            )
        ),
    )


def _validate_schema_revision(target: MigrationTarget) -> None:
    """Refuse a database whose schema revision is not one this code knows."""
    revisions = target.schema_revision.split(",") if target.schema_revision is not None else []
    if any(revision not in target.known_schema_revisions for revision in revisions):
        raise ValueError("database has an unknown schema revision")


def _validate_database_url_identity(target: MigrationTarget) -> None:
    """Check that the database and user the connection reached are the ones in the configured URL,
    and that the server is PostgreSQL on port 5432.
    """
    if target.database_name != target.url_database or target.database_user != target.url_username:
        raise ValueError("connected database identity does not match configured database URL")
    if not target.server_address or target.server_port != 5432:
        raise ValueError("database server address or port does not match PostgreSQL")


def _validate_compose_identity(
    target: MigrationTarget,
    *,
    repository_root: str | Path,
    expected_revision: str,
    require_revision: bool = True,
) -> None:
    """Check that the database is the verified development Compose container of this checkout: the
    project, the working folder, the PostgreSQL service and container, and the git revision must
    match, the server address must belong to that container, and the endpoint must be the port
    that Compose published. Raises ValueError otherwise.
    """
    compose = target.compose
    if compose is None:
        raise ValueError("development migration requires verified Compose identity")
    if compose.project != DEVELOPMENT_PROJECT:
        raise ValueError("Compose project is not the active development project")
    if Path(compose.working_dir).resolve() != Path(repository_root).resolve():
        raise ValueError("Compose working directory is not the active checkout")
    if compose.service != POSTGRES_SERVICE or compose.container_name != POSTGRES_CONTAINER:
        raise ValueError("Compose PostgreSQL container identity is not the authorized target")
    if target.git_revision != expected_revision:
        raise ValueError("Git source revision does not match the migration checkout")
    # PostgreSQL uses a revision-neutral upstream image. If Compose provides a
    # source label, require it to match; a missing label is not code provenance.
    if (
        require_revision
        and compose.source_revision
        and compose.source_revision != expected_revision
    ):
        raise ValueError("Compose source revision does not match the migration checkout")

    try:
        server_ip = ipaddress.ip_address(target.server_address.split("/")[0])
        network_ips = {ipaddress.ip_address(value) for value in compose.network_addresses}
    except ValueError as exc:
        raise ValueError("database server address is invalid") from exc
    if server_ip not in network_ips:
        raise ValueError("database server address is not owned by the inspected Compose container")

    host = target.url_host.lower()
    if host in LOCAL_HOSTS:
        if not any(
            host_port == target.url_port
            and container_port == target.server_port
            and binding_host in LOCAL_HOSTS
            for binding_host, host_port, container_port in compose.published_endpoints
        ):
            raise ValueError("database endpoint is not the active loopback-published Compose port")
    elif host in {POSTGRES_SERVICE, POSTGRES_CONTAINER}:
        if target.url_port != target.server_port:
            raise ValueError("database endpoint port does not match the Compose service")
    else:
        raise ValueError("database URL host is not an approved active Compose endpoint")


def validate_migration_target(
    target: MigrationTarget,
    *,
    repository_root: str | Path,
    expected_revision: str,
    ci: bool = False,
) -> None:
    """Allow only the exact active local DB or isolated CI test DB for migrations."""
    _validate_database_url_identity(target)
    _validate_schema_revision(target)

    if target.environment == "rds_cutover" and not ci:
        if (
            target.git_branch != "devloper"
            or target.git_revision != expected_revision
            or target.url_host != "just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com"
            or target.url_port != 5432
            or target.url_database != DEVELOPMENT_DATABASE
            or target.url_username != "j4p_admin"
            or target.database_user != "j4p_admin"
            or target.database_owner != "j4p_admin"
            or target.compose is not None
            or target.schema_revision != "c2d3e4f5a601"
            or os.environ.get("JUST4PARK_RDS_CUTOVER_SNAPSHOT_ID")
            != "just4park-dev-pre-final-cutover-20261210-1127"
        ):
            raise ValueError("RDS cutover migration identity or snapshot gate failed")
        return

    if target.environment == "rds_schema_upgrade":
        upgrade = RDS_BOOKING_GROUP_UPGRADE
        if (
            ci
            or target.git_branch != "devloper"
            or target.git_revision != expected_revision
            or target.url_host != RDS_DEV_HOST
            or target.url_port != 5432
            or target.url_database != DEVELOPMENT_DATABASE
            or target.url_username != RDS_ADMIN_USER
            or target.database_user != RDS_ADMIN_USER
            or target.database_owner != RDS_ADMIN_USER
            or target.compose is not None
            or target.schema_revision != upgrade["source_revision"]
            or target.destination_revision != upgrade["destination_revision"]
            or upgrade["destination_revision"] not in target.known_schema_revisions
            or os.environ.get(RDS_BOOKING_GROUP_SNAPSHOT_ENV) != upgrade["snapshot_id"]
        ):
            raise ValueError("RDS schema upgrade identity, revision, or snapshot gate failed")
        validate_snapshot_attestation(target.snapshot)
        return

    if target.environment == "ci" and ci:
        try:
            ci_test_port = int(os.environ.get("JUST4PARK_CI_TEST_DATABASE_PORT", "5432"))
        except ValueError as exc:
            raise ValueError("CI test database port must be a valid TCP port") from exc
        if (
            target.url_host.lower() not in LOCAL_HOSTS
            or not 1024 <= ci_test_port <= 65535
            or target.url_port != ci_test_port
            or target.url_database != TEST_DATABASE
            or target.url_username != CI_TEST_USER
            or target.database_name != TEST_DATABASE
            or target.database_user != CI_TEST_USER
            or target.is_superuser
            or target.database_owner != CI_TEST_USER
            or target.compose is not None
        ):
            raise ValueError("CI migration requires the isolated non-superuser test database")
        if target.git_revision != expected_revision:
            raise ValueError("Git revision does not match the CI migration checkout")
        return

    if target.environment == "migration_rehearsal" and not ci:
        project, database, username, container, port, volume = PUBLIC_PARKING_SPRINT11_REHEARSAL
        if target.git_branch != "devloper":
            raise ValueError("migration rehearsal is restricted to branch devloper")
        if (
            target.url_host != "127.0.0.1"
            or target.url_port != port
            or target.url_database != database
            or target.url_username != username
            or target.database_name != database
            or target.database_user != username
            or target.is_superuser
            or target.database_owner != username
        ):
            raise ValueError("migration rehearsal requires its isolated non-superuser database")
        compose = target.compose
        if compose is None:
            raise ValueError("migration rehearsal requires verified Compose identity")
        if (
            compose.project != project
            or Path(compose.working_dir).resolve() != Path(repository_root).resolve()
            or compose.service != POSTGRES_SERVICE
            or compose.container_name != container
            or compose.source_revision != expected_revision
            or compose.tmpfs_paths
            or compose.volume_mounts != (("volume", "/var/lib/postgresql/data", volume),)
            or target.git_revision != expected_revision
        ):
            raise ValueError(
                "migration rehearsal Compose identity, revision, or volume is not approved"
            )
        try:
            server_ip = ipaddress.ip_address(target.server_address.split("/")[0])
            network_ips = {ipaddress.ip_address(value) for value in compose.network_addresses}
        except ValueError as exc:
            raise ValueError("migration rehearsal database address is invalid") from exc
        if server_ip not in network_ips:
            raise ValueError("migration rehearsal DB address is outside its Compose network")
        if compose.published_endpoints != (("127.0.0.1", port, 5432),):
            raise ValueError("migration rehearsal must use only its dedicated loopback port")
        return

    if target.environment == "rds_migration_rehearsal" and not ci:
        profiles = (
            RDS_B14_MIGRATION_REHEARSAL,
            RDS_B14_INTEGRATION_TEST,
            RDS_B16_TIMESTAMP_REHEARSAL,
        )
        profile = next(
            (
                value
                for value in profiles
                if target.url_database == value[1]
                and target.url_username == value[2]
                and target.url_port == value[4]
            ),
            None,
        )
        if profile is None:
            raise ValueError("RDS rehearsal requires an exact approved isolated database profile")
        project, database, username, container, port, volume = profile
        if target.git_branch != "devloper":
            raise ValueError("RDS migration rehearsal is restricted to branch devloper")
        if (
            target.url_host != "127.0.0.1"
            or target.url_port != port
            or target.url_database != database
            or target.url_username != username
            or target.database_name != database
            or target.database_user != username
            or target.is_superuser
            or target.database_owner != username
        ):
            raise ValueError("RDS rehearsal requires its isolated non-superuser database")
        compose = target.compose
        if compose is None:
            raise ValueError("RDS rehearsal requires verified Compose identity")
        if (
            compose.project != project
            or Path(compose.working_dir).resolve() != Path(repository_root).resolve()
            or compose.service != POSTGRES_SERVICE
            or compose.container_name != container
            or compose.source_revision != expected_revision
            or compose.tmpfs_paths
            or compose.volume_mounts != (("volume", "/var/lib/postgresql/data", volume),)
            or target.git_revision != expected_revision
        ):
            raise ValueError("RDS rehearsal Compose identity, revision, or volume is not approved")
        try:
            server_ip = ipaddress.ip_address(target.server_address.split("/")[0])
            network_ips = {ipaddress.ip_address(value) for value in compose.network_addresses}
        except ValueError as exc:
            raise ValueError("RDS rehearsal database address is invalid") from exc
        if server_ip not in network_ips:
            raise ValueError("RDS rehearsal DB address is outside its Compose network")
        if compose.published_endpoints != (("127.0.0.1", port, 5432),):
            raise ValueError("RDS rehearsal must use only its dedicated loopback port")
        return

    if target.environment == "appeals_test" and not ci:
        profiles = (
            (
                APPEALS_TEST_PROJECT,
                APPEALS_TEST_DATABASE,
                APPEALS_TEST_USER,
                APPEALS_TEST_CONTAINER,
                APPEALS_TEST_PORT,
            ),
            APPEALS_MIGRATION_TEST,
            APPEALS_MIGRATION_TEST_V2,
            APPEALS_RUNTIME_MIGRATION_REHEARSAL,
            APPEALS_SERVICE_TEST,
            APPEALS_SPRINT05B_TEST,
        )
        profile = next(
            (
                value
                for value in profiles
                if target.url_port == value[4]
                and target.url_database == value[1]
                and target.url_username == value[2]
            ),
            None,
        )
        if profile is None:
            raise ValueError("Appeals test migration requires an approved isolated profile")
        project, database, username, container, port = profile
        if target.git_branch != "devloper":
            raise ValueError("Appeals test migrations are restricted to branch devloper")
        if (
            target.url_host.lower() != "127.0.0.1"
            or target.url_port != port
            or target.url_database != database
            or target.url_username != username
            or target.database_name != database
            or target.database_user != username
            or target.is_superuser
            or target.database_owner != username
        ):
            raise ValueError("Appeals test migration requires the isolated non-superuser database")
        compose = target.compose
        if compose is None:
            raise ValueError("Appeals test migration requires verified Compose identity")
        if (
            compose.project != project
            or Path(compose.working_dir).resolve() != Path(repository_root).resolve()
            or compose.service != POSTGRES_SERVICE
            or compose.container_name != container
            or compose.tmpfs_paths != ("/var/lib/postgresql/data",)
            or target.git_revision != expected_revision
            or compose.source_revision != expected_revision
        ):
            raise ValueError(
                "Appeals test Compose identity, tmpfs, or source revision is not approved"
            )
        try:
            server_ip = ipaddress.ip_address(target.server_address.split("/")[0])
            network_ips = {ipaddress.ip_address(value) for value in compose.network_addresses}
        except ValueError as exc:
            raise ValueError("Appeals test database server address is invalid") from exc
        if server_ip not in network_ips:
            raise ValueError(
                "Appeals test DB address does not belong to its inspected Compose service"
            )
        if not any(
            host_port == port and container_port == 5432 and binding_host == "127.0.0.1"
            for binding_host, host_port, container_port in compose.published_endpoints
        ):
            raise ValueError("Appeals test endpoint must use the dedicated loopback port")
        return

    if target.environment != "development" or ci:
        raise ValueError("unapproved database environment classification")
    if target.git_branch != "devloper":
        raise ValueError("development migration is restricted to branch devloper")
    if target.url_database != DEVELOPMENT_DATABASE or target.url_username != DEVELOPMENT_USER:
        raise ValueError("development migration is restricted to the active just4park database")
    if target.database_name != DEVELOPMENT_DATABASE or target.database_user != DEVELOPMENT_USER:
        raise ValueError("connected database identity is not the active development database")
    _validate_compose_identity(
        target, repository_root=repository_root, expected_revision=expected_revision
    )


def validate_test_target(
    target: MigrationTarget,
    *,
    repository_root: str | Path,
    approved_database: str | None,
    ci: bool = False,
) -> None:
    """Permit destructive fixtures only on the named isolated test database."""
    _validate_database_url_identity(target)
    if target.environment == "rds_migration_rehearsal" and not ci:
        if approved_database != RDS_B14_INTEGRATION_TEST[1]:
            raise ValueError(
                "B14 destructive tests require explicit approval for the isolated test DB"
            )
        validate_migration_target(
            target,
            repository_root=repository_root,
            expected_revision=target.git_revision,
            ci=False,
        )
        return
    if approved_database != TEST_DATABASE:
        raise ValueError("destructive tests require explicit approval for just4park_test")
    if target.environment == "ci" and ci:
        try:
            ci_test_port = int(os.environ.get("JUST4PARK_CI_TEST_DATABASE_PORT", "5432"))
        except ValueError as exc:
            raise ValueError("CI test database port must be a valid TCP port") from exc
        if (
            target.url_host.lower() not in LOCAL_HOSTS
            or not 1024 <= ci_test_port <= 65535
            or target.url_port != ci_test_port
            or target.url_database != TEST_DATABASE
            or target.url_username != CI_TEST_USER
            or target.database_name != TEST_DATABASE
            or target.database_user != CI_TEST_USER
            or target.is_superuser
            or target.database_owner != CI_TEST_USER
            or target.compose is not None
        ):
            raise ValueError(
                "CI destructive tests require the isolated non-superuser test database"
            )
        return
    if target.environment != "test" or ci:
        raise ValueError("unapproved destructive-test environment classification")
    if target.git_branch != "devloper":
        raise ValueError("destructive local tests are restricted to branch devloper")
    if (
        target.url_host.lower() not in LOCAL_HOSTS
        or target.url_port != 5433
        or target.url_database != TEST_DATABASE
        or target.url_username != TEST_USER
        or target.database_name != TEST_DATABASE
        or target.database_user != TEST_USER
        or target.is_superuser
        or target.database_owner != TEST_USER
    ):
        raise ValueError("local destructive tests require the isolated non-superuser test database")
    compose_target = target.compose
    if compose_target is None:
        raise ValueError("local destructive tests require verified Compose identity")
    _validate_compose_identity(
        target,
        repository_root=repository_root,
        expected_revision=target.git_revision,
        require_revision=False,
    )


def migration_target_from_row(
    *,
    environment: str,
    url_host: str,
    url_port: int | None,
    url_database: str,
    url_username: str,
    row: Any,
    known_schema_revisions: frozenset[str],
    compose: ComposeTarget | None,
    git_revision: str,
    git_branch: str | None = None,
) -> MigrationTarget:
    """Build a target record from one complete read-only PostgreSQL identity row."""
    (
        database_name,
        database_user,
        server_address,
        server_port,
        is_superuser,
        database_owner,
        schema_revision,
    ) = row
    return MigrationTarget(
        environment=environment,
        url_host=url_host,
        url_port=url_port,
        url_database=url_database,
        url_username=url_username,
        database_name=database_name,
        database_user=database_user,
        server_address=server_address or "",
        server_port=server_port,
        git_revision=git_revision,
        schema_revision=schema_revision,
        known_schema_revisions=known_schema_revisions,
        compose=compose,
        git_branch=git_branch,
        is_superuser=is_superuser,
        database_owner=database_owner,
    )
