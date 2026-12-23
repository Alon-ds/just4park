"""Read-only check that a database schema matches the backend code about to run.

Fails (exit 1) when the database is behind the Alembic head of this checkout or
is missing any column, table or index the ORM models expect. Run it against
the target database before deploying or restarting backend services, so a
missing migration surfaces as a clear deploy failure instead of HTTP 500s.

    python -m scripts.check_schema_compatibility
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import MetaData, inspect, text
from sqlalchemy.engine import Connection

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class SchemaReport:
    database_revisions: tuple[str, ...]
    code_heads: tuple[str, ...]
    missing_tables: list[str] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)
    missing_indexes: list[str] = field(default_factory=list)

    @property
    def revision_ok(self) -> bool:
        return set(self.database_revisions) == set(self.code_heads)

    @property
    def compatible(self) -> bool:
        return (
            self.revision_ok
            and not self.missing_tables
            and not self.missing_columns
            and not self.missing_indexes
        )

    def lines(self) -> list[str]:
        out = [
            f"database revision: {','.join(self.database_revisions) or '<none>'}",
            f"code head:         {','.join(self.code_heads)}",
        ]
        if not self.revision_ok:
            out.append("ERROR: database is not at the Alembic head of this checkout")
        out += [f"ERROR: missing table {name}" for name in self.missing_tables]
        out += [f"ERROR: missing column {name}" for name in self.missing_columns]
        out += [f"ERROR: missing index {name}" for name in self.missing_indexes]
        out.append("SCHEMA COMPATIBLE" if self.compatible else "SCHEMA INCOMPATIBLE")
        return out


def compare_schema(
    *,
    metadata: MetaData,
    database_revisions: tuple[str, ...],
    code_heads: tuple[str, ...],
    database_columns: dict[str, set[str]],
    database_indexes: dict[str, set[str]],
) -> SchemaReport:
    report = SchemaReport(tuple(sorted(database_revisions)), tuple(sorted(code_heads)))
    for table in metadata.sorted_tables:
        if table.name not in database_columns:
            report.missing_tables.append(table.name)
            continue
        present = database_columns[table.name]
        report.missing_columns += [
            f"{table.name}.{column.name}" for column in table.columns if column.name not in present
        ]
        indexes = database_indexes.get(table.name, set())
        report.missing_indexes += [
            f"{table.name}.{index.name}"
            for index in table.indexes
            if index.name and index.name not in indexes
        ]
    return report


def code_heads() -> tuple[str, ...]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    return tuple(script.get_heads())


def inspect_database(connection: Connection, metadata: MetaData) -> SchemaReport:
    connection.execute(text("SET TRANSACTION READ ONLY"))
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    revisions: tuple[str, ...] = ()
    if "alembic_version" in tables:
        revisions = tuple(
            row[0] for row in connection.execute(text("SELECT version_num FROM alembic_version"))
        )
    wanted = {table.name for table in metadata.sorted_tables} & tables
    columns = {name: {c["name"] for c in inspector.get_columns(name)} for name in wanted}
    indexes = {
        name: {i["name"] for i in inspector.get_indexes(name) if i.get("name")} for name in wanted
    }
    return compare_schema(
        metadata=metadata,
        database_revisions=revisions,
        code_heads=code_heads(),
        database_columns=columns,
        database_indexes=indexes,
    )


async def run() -> SchemaReport:
    from sqlalchemy.ext.asyncio import create_async_engine

    import services.shared.models  # noqa: F401  (register every table)
    from services.shared.config import settings
    from services.shared.database import Base, database_connect_args

    engine = create_async_engine(settings.DATABASE_URL, connect_args=database_connect_args())
    try:
        async with engine.connect() as connection:
            report = await connection.run_sync(inspect_database, Base.metadata)
            await connection.rollback()
    finally:
        await engine.dispose()
    return report


def main() -> int:
    report = asyncio.run(run())
    for line in report.lines():
        print(line)
    return 0 if report.compatible else 1


if __name__ == "__main__":
    sys.exit(main())
