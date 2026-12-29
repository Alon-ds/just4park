import asyncio
import os
from dataclasses import replace
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool, text
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from scripts.db.database_target_guard import (
    APPEALS_MIGRATION_TEST,
    APPEALS_MIGRATION_TEST_V2,
    APPEALS_RUNTIME_MIGRATION_REHEARSAL,
    APPEALS_SPRINT05B_TEST,
    MIGRATION_DATABASE_ENVIRONMENTS,
    PUBLIC_PARKING_SPRINT11_REHEARSAL,
    RDS_B14_MIGRATION_REHEARSAL,
    RDS_B16_TIMESTAMP_REHEARSAL,
    RDS_BOOKING_GROUP_UPGRADE,
    current_git_branch,
    describe_rds_snapshot,
    expected_source_revision,
    inspect_compose_postgres,
    migration_target_from_row,
    validate_migration_target,
)
from services.shared.config import settings
from services.shared.database import Base, database_connect_args
from services.shared.models import *  # noqa: F403

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("%", "%%"))
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    raise RuntimeError(
        "Offline Alembic migrations are disabled: database identity cannot be verified"
    )


def do_run_migrations(connection: Connection) -> None:
    """Run the migrations on a connection, but only after its database identity is verified."""
    validate_migration_connection(connection)
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


def validate_migration_connection(connection: Connection) -> None:
    """Verify full database and checkout identity before Alembic mutates it."""
    environment = os.environ.get("JUST4PARK_DATABASE_CLASS", "")
    ci = os.environ.get("CI", "").lower() == "true"
    if environment not in MIGRATION_DATABASE_ENVIRONMENTS:
        raise RuntimeError("Refusing migration: set an approved database class")
    if environment in {"ci", "appeals_test"} and not ci and environment == "ci":
        raise RuntimeError("Refusing CI migration outside CI")
    if environment == "development" and ci:
        raise RuntimeError("Refusing development migration inside CI")

    has_version = connection.dialect.has_table(connection, "alembic_version")
    revision_expression = (
        "(SELECT string_agg(version_num, ',' ORDER BY version_num) FROM alembic_version)"
        if has_version
        else "NULL"
    )
    identity = connection.execute(
        text(
            f"""SELECT current_database(), current_user, inet_server_addr()::text,
                      inet_server_port(), role.rolsuper,
                      pg_get_userbyid(database.datdba),
                      {revision_expression}
               FROM pg_database AS database
               JOIN pg_roles AS role ON role.rolname = current_user
               WHERE database.datname = current_database()"""
        )
    ).one()
    if environment in {"rds_cutover", "rds_schema_upgrade"}:
        ssl_enabled = connection.execute(
            text("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
        ).scalar_one()
        if not ssl_enabled or not settings.DATABASE_SSL_CA or not settings.DATABASE_PASSWORD_FILE:
            raise RuntimeError("RDS migration requires verified TLS and protected credentials")
    root = Path(__file__).resolve().parent.parent
    expected_revision = expected_source_revision(root)
    script = context.script
    known_revisions = frozenset(revision.revision for revision in script.walk_revisions())
    configured_url = make_url(settings.DATABASE_URL)
    target = migration_target_from_row(
        environment=environment,
        url_host=configured_url.host or "",
        url_port=configured_url.port,
        url_database=configured_url.database or "",
        url_username=configured_url.username or "",
        row=identity,
        known_schema_revisions=known_revisions,
        compose=(
            None
            if ci or environment in {"rds_cutover", "rds_schema_upgrade"}
            else inspect_compose_postgres(
                next(
                    (
                        profile[3]
                        for profile in (
                            APPEALS_MIGRATION_TEST,
                            APPEALS_MIGRATION_TEST_V2,
                            APPEALS_RUNTIME_MIGRATION_REHEARSAL,
                            APPEALS_SPRINT05B_TEST,
                            RDS_B14_MIGRATION_REHEARSAL,
                            RDS_B16_TIMESTAMP_REHEARSAL,
                        )
                        if environment == "appeals_test" and configured_url.database == profile[1]
                    ),
                    PUBLIC_PARKING_SPRINT11_REHEARSAL[3]
                    if environment == "migration_rehearsal"
                    else RDS_B16_TIMESTAMP_REHEARSAL[3]
                    if environment == "rds_migration_rehearsal"
                    and configured_url.database == RDS_B16_TIMESTAMP_REHEARSAL[1]
                    else RDS_B14_MIGRATION_REHEARSAL[3]
                    if environment == "rds_migration_rehearsal"
                    else "appeals-sprint02-test-postgres-1"
                    if environment == "appeals_test"
                    else "just4park-postgres-1",
                )
            )
        ),
        git_revision=expected_revision,
        git_branch=current_git_branch(root),
    )
    if environment == "rds_schema_upgrade":
        import boto3

        destination = context.get_revision_argument()
        target = replace(
            target,
            destination_revision=destination if isinstance(destination, str) else None,
            snapshot=describe_rds_snapshot(
                boto3.client("rds", region_name="us-east-1"),
                RDS_BOOKING_GROUP_UPGRADE["snapshot_id"],
            ),
        )
    validate_migration_target(
        target,
        repository_root=root,
        expected_revision=expected_revision,
        ci=ci,
    )


async def run_async_migrations() -> None:
    """In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=database_connect_args(),
    )

    # Start the transaction at the engine boundary. The identity checks below
    # execute SQL before Alembic configures its context, which autobegins a
    # SQLAlchemy transaction. If that transaction is only owned by `connect()`
    # it is rolled back when the connection closes, even though Alembic logs a
    # successful upgrade. `engine.begin()` owns and commits the full migration.
    async with connectable.begin() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""

    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
