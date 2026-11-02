"""Database operations for hosted accounts, sessions, settings, and usage."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine

from mentor.hosted.tables import app_settings, audit, sessions, usage, users
from mentor.storage.backend import StoreError, validate_owner

EMAIL_SHAPE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def clean_email(email: str) -> str:
    value = email.strip().lower() if isinstance(email, str) else ""
    try:
        validate_owner(value)
    except StoreError:
        raise StoreError("invalid") from None
    if not EMAIL_SHAPE.fullmatch(value):
        raise StoreError("invalid")
    return value


def now_text() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class AccountStore:
    def __init__(self, engine: Engine):
        self.engine = engine

    def _run(self, fn):
        try:
            return fn()
        except StoreError:
            raise
        except Exception:
            raise StoreError("unavailable") from None

    def get_user(self, email):
        email = clean_email(email)
        return self._run(lambda: self._select_one(users, users.c.email == email))

    def get_authorization_state(self, email):
        """Fetch the user, revocation cutoff, and active session in one round trip."""
        email = clean_email(email)

        def op():
            selected = [column.label(f"user_{column.name}") for column in users.columns]
            selected.extend(column.label(f"session_{column.name}") for column in sessions.columns)
            statement = (
                select(*selected)
                .select_from(users.outerjoin(sessions, users.c.email == sessions.c.email))
                .where(users.c.email == email)
            )
            with self.engine.connect() as conn:
                result = conn.execute(statement).mappings().first()
            if result is None:
                return None, None
            user = {column.name: result[f"user_{column.name}"] for column in users.columns}
            session_id = result["session_session_id"]
            session = (
                {column.name: result[f"session_{column.name}"] for column in sessions.columns}
                if session_id is not None
                else None
            )
            return user, session

        return self._run(op)

    def get_revoked_before(self, email):
        """Read this session's revocation cutoff on every full app rerun."""
        email = clean_email(email)

        def op():
            with self.engine.connect() as conn:
                value = conn.execute(
                    select(users.c.sessions_revoked_before).where(users.c.email == email)
                ).scalar_one_or_none()
            return int(value or 0)

        return self._run(op)

    def list_users(self):
        return self._run(lambda: self._select_all(users, users.c.email))

    def put_user(self, values):
        email = clean_email(values["email"])
        row = {**values, "email": email}
        return self._run(lambda: self._upsert(users, row, "email"))

    def repair_bootstrap_admin(self, email, *, name, default_key_policy, default_quota):
        email = clean_email(email)

        def op():
            now = now_text()
            with self.engine.begin() as conn:
                row = conn.execute(select(users).where(users.c.email == email)).mappings().first()
                if row:
                    # A bootstrap repair only forces these access fields.
                    conn.execute(
                        update(users).where(users.c.email == email).values(
                            role="admin", status="active", expires_at=None
                        )
                    )
                else:
                    conn.execute(insert(users).values(
                        email=email, name=name or "", role="admin", status="active", expires_at=None,
                        key_policy=default_key_policy, monthly_token_quota=default_quota,
                        sessions_revoked_before=0, created_at=now, updated_at=now,
                    ))
                return dict(conn.execute(select(users).where(users.c.email == email)).mappings().one())

        return self._run(op)

    def transaction(self, operation, *, passthrough=()):
        """Run one account mutation and its audit entry in a single safe transaction."""
        try:
            with self.engine.begin() as conn:
                return operation(conn)
        except StoreError:
            raise
        except passthrough:
            raise
        except Exception:
            raise StoreError("unavailable") from None

    def delete_user(self, email):
        email = clean_email(email)

        def op():
            with self.engine.begin() as conn:
                conn.execute(delete(users).where(users.c.email == email))
                conn.execute(delete(sessions).where(sessions.c.email == email))

        return self._run(op)

    def get_session(self, email):
        email = clean_email(email)
        return self._run(lambda: self._select_one(sessions, sessions.c.email == email))

    def claim_session(self, email, session_id, login_iat, device_label, ua_hash, now=None):
        email = clean_email(email)
        timestamp = now or now_text()
        row = dict(
            email=email,
            session_id=session_id,
            login_iat=login_iat,
            device_label=device_label,
            ua_hash=ua_hash,
            started_at=timestamp,
            last_seen=timestamp,
        )
        def op():
            with self.engine.begin() as conn:
                # Always lock the user before the session to match sign-out/removal order.
                user_query = select(users.c.sessions_revoked_before).where(users.c.email == email)
                if conn.dialect.name == "postgresql":
                    user_query = user_query.with_for_update()
                revoked_before = conn.execute(user_query).scalar_one_or_none()
                if revoked_before is None or int(login_iat) <= int(revoked_before):
                    return False
                session_query = select(sessions.c.session_id).where(sessions.c.email == email)
                if conn.dialect.name == "postgresql":
                    session_query = session_query.with_for_update()
                existing = conn.execute(session_query).scalar_one_or_none()
                if existing is None:
                    statement = insert(sessions).values(**row)
                    if conn.dialect.name == "sqlite":
                        statement = sqlite_insert(sessions).values(**row).on_conflict_do_nothing(
                            index_elements=[sessions.c.email]
                        )
                    elif conn.dialect.name == "postgresql":
                        statement = pg_insert(sessions).values(**row).on_conflict_do_nothing(
                            index_elements=[sessions.c.email]
                        )
                    conn.execute(statement)
                else:
                    conn.execute(
                        update(sessions)
                        .where(
                            sessions.c.email == email,
                            sessions.c.login_iat <= int(login_iat),
                        )
                        .values(**row)
                    )
                owner = conn.execute(
                    select(sessions.c.session_id).where(sessions.c.email == email)
                ).scalar_one_or_none()
                return owner == session_id

        return self._run(op)

    def touch_session(self, email, session_id, last_seen=None):
        email = clean_email(email)
        return self._run(
            lambda: self._update(
                sessions,
                (sessions.c.email == email) & (sessions.c.session_id == session_id),
                {"last_seen": last_seen or now_text()},
            )
        )

    def owns_session(self, email, session_id):
        row = self.get_session(email)
        return bool(row and row["session_id"] == session_id)

    def delete_session(self, email):
        email = clean_email(email)
        return self._run(lambda: self._delete(sessions, sessions.c.email == email))

    def add_usage(self, row):
        email = clean_email(row["email"])
        return self._run(lambda: self._insert(usage, {**row, "email": email}))

    def list_usage(self, *, email=None, since=None, month=None):
        def op():
            stmt = select(usage)
            if email:
                stmt = stmt.where(usage.c.email == clean_email(email))
            if since:
                stmt = stmt.where(usage.c.ts >= since)
            if month:
                stmt = stmt.where(usage.c.ts >= month + "-01", usage.c.ts < _next_month(month) + "-01")
            return self._select_stmt(stmt.order_by(usage.c.ts))

        return self._run(op)

    def get_setting(self, name):
        row = self._run(lambda: self._select_one(app_settings, app_settings.c.name == name))
        return row

    def set_setting(self, name, value_json, updated_at=None):
        return self._run(
            lambda: self._upsert(
                app_settings,
                {"name": name, "value_json": value_json, "updated_at": updated_at or now_text()},
                "name",
            )
        )

    def add_audit(self, row):
        return self._run(lambda: self._insert(audit, row))

    def list_audit(self, limit=100):
        return self._run(
            lambda: self._select_stmt(select(audit).order_by(audit.c.row_id.desc()).limit(limit))
        )

    def list_sessions(self):
        return self._run(lambda: self._select_stmt(select(sessions).order_by(sessions.c.email)))

    def _select_stmt(self, stmt):
        with self.engine.connect() as conn:
            return [dict(row) for row in conn.execute(stmt).mappings().all()]

    def _select_one(self, table, where):
        with self.engine.connect() as conn:
            row = conn.execute(select(table).where(where)).mappings().first()
            return dict(row) if row else None

    def _select_all(self, table, order):
        return self._select_stmt(select(table).order_by(order))

    def _upsert(self, table, row, pk):
        with self.engine.begin() as conn:
            found = conn.execute(select(table.c[pk]).where(table.c[pk] == row[pk])).first()
            if found:
                conn.execute(update(table).where(table.c[pk] == row[pk]).values(**row))
            else:
                conn.execute(insert(table).values(**row))
        return row

    def _update(self, table, where, values):
        with self.engine.begin() as conn:
            return conn.execute(update(table).where(where).values(**values)).rowcount

    def _delete(self, table, where):
        with self.engine.begin() as conn:
            return conn.execute(delete(table).where(where)).rowcount

    def _insert(self, table, row):
        with self.engine.begin() as conn:
            result = conn.execute(insert(table).values(**row))
            return result.inserted_primary_key[0]


def _next_month(month):
    year, number = map(int, month.split("-"))
    return f"{year + (number == 12):04d}-{1 if number == 12 else number + 1:02d}"
