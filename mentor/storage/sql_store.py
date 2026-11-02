"""SQLAlchemy Core storage for hosted deployments.

schema changes need a migration from 7b on.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    delete,
    event,
    insert,
    inspect,
    select,
    update,
)
from sqlalchemy.engine import Engine

from mentor.config import StorageConfig
from mentor.models import Project
from mentor.storage.backend import (
    STATE_NAMES,
    ProjectMeta,
    StoreError,
    ensure_attempt_id,
    valid_attempt,
    validate_owner,
    validate_project_id,
)
from mentor.storage.snapshot import project_for_storage

metadata = MetaData()
projects = Table(
    "projects",
    metadata,
    Column("owner_email", Text, primary_key=True),
    Column("id", String(32), primary_key=True),
    Column("name", Text, nullable=False),
    Column("stage_id", Text, nullable=False),
    Column("progress", Integer, nullable=False),
    Column("data_json", Text, nullable=False),
    Column("memory_md", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
)
practice_attempts = Table(
    "practice_attempts",
    metadata,
    Column("row_id", Integer, primary_key=True, autoincrement=True),
    Column("email", Text, nullable=False),
    Column("attempt_id", String(32), nullable=False),
    Column("ts", Text),
    Column("mode", Text),
    Column("item_id", Text),
    Column("skill", Text),
    Column("score", Integer),
    Column("passed", Boolean),
    Column("issue_kinds", Text),
    Column("seconds", Float),
)
Index("ix_practice_attempts_email", practice_attempts.c.email)
Index("ux_practice_attempts_email_id", practice_attempts.c.email, practice_attempts.c.attempt_id, unique=True)
user_state = Table(
    "user_state",
    metadata,
    Column("email", Text, primary_key=True),
    Column("name", Text, primary_key=True),
    Column("value_json", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
)


def make_engine(url: str) -> Engine:
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    try:
        engine = create_engine(url, pool_pre_ping=True)
        configure_sqlite_engine(engine)
        from mentor.storage.migrations import migrate

        migrate(engine)
        return engine
    except Exception:
        raise StoreError("unavailable") from None


def configure_sqlite_engine(engine: Engine) -> Engine:
    """Make SQLite transactions lock before their first read or fenced write."""
    if engine.dialect.name != "sqlite" or getattr(engine, "_mentor_sqlite_immediate", False):
        return engine
    engine._mentor_sqlite_immediate = True

    @event.listens_for(engine, "connect")
    def _disable_driver_transactions(dbapi_connection, _connection_record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin_immediate(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


class SqlStore:
    def __init__(self, engine: Engine, cfg: StorageConfig):
        self.engine, self.cfg = engine, cfg
        try:
            from mentor.storage.migrations import migrate

            migrate(engine)
            inspector = inspect(engine)
            for table in metadata.sorted_tables:
                actual = {column["name"] for column in inspector.get_columns(table.name)}
                expected = {column.name for column in table.columns}
                if not expected <= actual:
                    raise StoreError("unavailable")
            attempts_columns = {column["name"] for column in inspector.get_columns("practice_attempts")}
            if "attempt_id" not in attempts_columns:
                raise StoreError("unavailable")
        except StoreError:
            raise
        except Exception:
            raise StoreError("unavailable") from None

    def list_projects(self, owner: str) -> list[ProjectMeta]:
        validate_owner(owner)
        try:
            with self.engine.connect() as conn:
                rows = (
                    conn.execute(
                        select(
                            projects.c.id,
                            projects.c.name,
                            projects.c.stage_id,
                            projects.c.progress,
                            projects.c.updated_at,
                        )
                        .where(projects.c.owner_email == owner)
                        .order_by(projects.c.updated_at.desc())
                    )
                    .mappings()
                    .all()
                )
            return [ProjectMeta(**dict(row)) for row in rows]
        except Exception:
            raise StoreError("unavailable") from None

    def load_project(self, owner: str, project_id: str) -> tuple[Project, str]:
        validate_project_id(project_id)
        validate_owner(owner)
        try:
            with self.engine.connect() as conn:
                row = (
                    conn.execute(
                        select(projects.c.data_json, projects.c.memory_md).where(
                            projects.c.owner_email == owner, projects.c.id == project_id
                        )
                    )
                    .mappings()
                    .first()
                )
            if row is None:
                raise StoreError("not_found")
            project = Project.from_dict(json.loads(row["data_json"]))
            if project.id != project_id:
                raise ValueError
            return project, row["memory_md"]
        except StoreError:
            raise
        except Exception:
            raise StoreError("invalid") from None

    def save_project(self, owner: str, project: Project, memory_md: str, *, fence=None) -> None:
        self.save_snapshot(
            owner,
            project.id,
            {
                "name": project.name,
                "stage_id": project.current_stage_id,
                "progress": project.overall_progress(),
                "updated_at": project.updated_at,
            },
            json.dumps(project_for_storage(project, "sql"), ensure_ascii=False, separators=(",", ":")),
            memory_md,
            fence=fence,
        )

    def save_snapshot(
        self, owner: str, project_id: str, meta: dict, data_json: str, memory_md: str, *, fence=None
    ) -> None:
        validate_project_id(project_id)
        validate_owner(owner)
        data = data_json
        if len(data.encode("utf-8")) > self.cfg.max_project_bytes:
            raise StoreError("too_large", used_bytes=len(data.encode("utf-8")))
        values = {
            "name": meta["name"],
            "stage_id": meta["stage_id"],
            "progress": meta["progress"],
            "data_json": data,
            "memory_md": memory_md,
            "updated_at": meta["updated_at"],
        }
        try:
            with self.engine.begin() as conn:
                _assert_fence(conn, fence)
                found = conn.execute(
                    select(projects.c.id).where(projects.c.owner_email == owner, projects.c.id == project_id)
                ).first()
                if found:
                    conn.execute(
                        update(projects)
                        .where(projects.c.owner_email == owner, projects.c.id == project_id)
                        .values(**values)
                    )
                else:
                    count = conn.execute(select(projects.c.id).where(projects.c.owner_email == owner)).all()
                    if len(count) >= self.cfg.max_projects:
                        raise StoreError("limit")
                    conn.execute(insert(projects).values(owner_email=owner, id=project_id, **values))
        except StoreError:
            raise
        except Exception:
            raise StoreError("unavailable") from None

    def delete_project(self, owner: str, project_id: str, *, fence=None) -> None:
        validate_project_id(project_id)
        validate_owner(owner)
        try:
            with self.engine.begin() as conn:
                _assert_fence(conn, fence)
                result = conn.execute(
                    delete(projects).where(projects.c.owner_email == owner, projects.c.id == project_id)
                )
            if not result.rowcount:
                raise StoreError("not_found")
        except StoreError:
            raise
        except Exception:
            raise StoreError("unavailable") from None

    def add_attempt(self, owner: str, attempt: dict, *, fence=None) -> None:
        validate_owner(owner)
        attempt = ensure_attempt_id(attempt)
        if not valid_attempt(attempt):
            raise StoreError("invalid")
        try:
            values = dict(attempt)
            values["email"] = owner
            values["issue_kinds"] = json.dumps(values.get("issue_kinds", []), ensure_ascii=False)
            with self.engine.begin() as conn:
                _assert_fence(conn, fence)
                exists = conn.execute(
                    select(practice_attempts.c.row_id).where(
                        practice_attempts.c.email == owner,
                        practice_attempts.c.attempt_id == values["attempt_id"],
                    )
                ).first()
                if exists:
                    return
                conn.execute(insert(practice_attempts).values(**values))
                old = conn.execute(
                    select(practice_attempts.c.row_id)
                    .where(practice_attempts.c.email == owner)
                    .order_by(practice_attempts.c.row_id.desc())
                    .offset(self.cfg.max_practice_attempts)
                ).all()
                if old:
                    conn.execute(
                        delete(practice_attempts).where(practice_attempts.c.row_id.in_([r[0] for r in old]))
                    )
        except StoreError:
            raise
        except Exception:
            raise StoreError("unavailable") from None

    def attempts(self, owner: str) -> list[dict]:
        validate_owner(owner)
        try:
            with self.engine.connect() as conn:
                rows = (
                    conn.execute(
                        select(practice_attempts)
                        .where(practice_attempts.c.email == owner)
                        .order_by(practice_attempts.c.row_id)
                    )
                    .mappings()
                    .all()
                )
            result = []
            for row in rows:
                item = dict(row)
                item.pop("row_id", None)
                item.pop("email", None)
                if "attempt_id" not in item:
                    item["attempt_id"] = hashlib.sha256(
                        json.dumps(
                            {key: value for key, value in item.items() if key != "attempt_id"},
                            sort_keys=True,
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ).encode()
                    ).hexdigest()[:32]
                try:
                    item["issue_kinds"] = json.loads(item.get("issue_kinds") or "[]")
                except ValueError:
                    continue
                if valid_attempt(item):
                    result.append(item)
            return result
        except Exception:
            raise StoreError("unavailable") from None

    def load_state(self, owner: str, name: str) -> dict:
        if name not in STATE_NAMES:
            raise KeyError(name)
        validate_owner(owner)
        try:
            with self.engine.connect() as conn:
                value = conn.execute(
                    select(user_state.c.value_json).where(
                        user_state.c.email == owner, user_state.c.name == name
                    )
                ).scalar_one_or_none()
        except Exception:
            raise StoreError("unavailable") from None
        try:
            parsed = json.loads(value) if value else {}
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def save_state(self, owner: str, name: str, value: dict, *, fence=None) -> None:
        if name not in STATE_NAMES:
            raise KeyError(name)
        validate_owner(owner)
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        try:
            with self.engine.begin() as conn:
                _assert_fence(conn, fence)
                found = conn.execute(
                    select(user_state.c.name).where(user_state.c.email == owner, user_state.c.name == name)
                ).first()
                fields = {"value_json": encoded, "updated_at": datetime.now(UTC).isoformat()}
                if found:
                    conn.execute(
                        update(user_state)
                        .where(user_state.c.email == owner, user_state.c.name == name)
                        .values(**fields)
                    )
                else:
                    conn.execute(insert(user_state).values(email=owner, name=name, **fields))
        except StoreError:
            raise
        except Exception:
            raise StoreError("unavailable") from None


def _assert_fence(conn, fence) -> None:
    """Hold the active session row while a hosted mutation commits."""
    if fence is None:
        return
    email, session_id = fence
    from mentor.hosted.tables import sessions

    statement = select(sessions.c.session_id).where(
        sessions.c.email == email, sessions.c.session_id == session_id
    )
    if conn.dialect.name == "postgresql":
        statement = statement.with_for_update()
    if conn.execute(statement).scalar_one_or_none() is None:
        raise StoreError("taken_over")
