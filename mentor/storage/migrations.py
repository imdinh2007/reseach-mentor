"""Small ordered SQL schema migrations; each version commits as one unit."""

from sqlalchemy import Column, MetaData, Table, Text, inspect, select, update
from sqlalchemy.engine import Engine

from mentor.storage.backend import StoreError
from mentor.storage.sql_store import metadata, practice_attempts, projects, user_state

BASELINE_TABLES = [projects, practice_attempts, user_state]

schema_meta = Table(
    "schema_meta", MetaData(), Column("name", Text, primary_key=True), Column("value", Text)
)


def _check_stage7_columns(engine: Engine) -> None:
    """Reject a partial or incompatible stage-7 schema before adding hosted tables."""
    inspector = inspect(engine)
    for table_name in ("projects", "practice_attempts", "user_state"):
        actual = {column["name"] for column in inspector.get_columns(table_name)}
        expected = {column.name for column in metadata.tables[table_name].columns}
        if not expected <= actual:
            raise StoreError("unavailable")
    attempts = {column["name"] for column in inspector.get_columns("practice_attempts")}
    if "attempt_id" not in attempts:
        raise StoreError("unavailable")


def migrate(engine: Engine) -> None:
    """Bring a stage-7 database forward without discarding existing rows."""
    try:
        schema_meta.create(engine, checkfirst=True)
        with engine.begin() as conn:
            version_row = conn.execute(
                select(schema_meta.c.value).where(schema_meta.c.name == "schema_version")
            ).first()
            if version_row is None:
                # Reuse the migration transaction's connection while BEGIN IMMEDIATE holds its lock.
                names = set(inspect(conn).get_table_names())
                legacy = {"projects", "practice_attempts", "user_state"} <= names
                version = 1 if legacy else 0
                conn.execute(schema_meta.insert().values(name="schema_version", value=str(version)))
            else:
                version = int(version_row[0])
            if version > 2:
                raise StoreError("unavailable")
        if version < 1:
            with engine.begin() as conn:
                metadata.create_all(conn, tables=BASELINE_TABLES)
                conn.execute(
                    update(schema_meta).where(schema_meta.c.name == "schema_version").values(value="1")
                )
            _check_stage7_columns(engine)
        elif version == 1:
            _check_stage7_columns(engine)
        if version < 2:
            from mentor.hosted import tables as _hosted_tables  # register tables on shared metadata

            hosted_tables = [
                _hosted_tables.users,
                _hosted_tables.sessions,
                _hosted_tables.usage,
                _hosted_tables.audit,
                _hosted_tables.app_settings,
            ]
            with engine.begin() as conn:
                metadata.create_all(conn, tables=hosted_tables)
                conn.execute(
                    update(schema_meta).where(schema_meta.c.name == "schema_version").values(value="2")
                )
    except StoreError:
        raise
    except Exception:
        raise StoreError("unavailable") from None
