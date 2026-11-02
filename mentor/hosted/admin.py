"""Role-checked account administration services; UI never owns authorization."""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime

from sqlalchemy import delete, insert, select, update

from mentor.hosted.accounts import AccountStore, clean_email, now_text
from mentor.hosted.tables import app_settings, audit, sessions, users
from mentor.storage.backend import StoreError


class PermissionDenied(Exception):
    """The requested administration action is not allowed."""


def _store(store):
    return store if isinstance(store, AccountStore) else AccountStore(store)


def _bootstrap_emails(emails):
    return {str(email).strip().lower() for email in emails}


def _require_admin(conn, actor_email, bootstrap_emails):
    actor = clean_email(actor_email)
    row = conn.execute(select(users).where(users.c.email == actor)).mappings().first()
    if actor in _bootstrap_emails(bootstrap_emails):
        return actor
    expired = row and row["expires_at"] and date.fromisoformat(row["expires_at"]) < datetime.now(UTC).date()
    if not row or row["role"] != "admin" or row["status"] != "active" or expired:
        raise PermissionDenied("admin required")
    return actor


def _audit(conn, actor, action, target, detail=None):
    conn.execute(insert(audit).values(
        ts=now_text(), admin_email=actor, action=action, target=target,
        detail=json.dumps(detail or {}, sort_keys=True, separators=(",", ":")),
    ))


def require_admin(store, actor_email, bootstrap_emails=()):
    db = _store(store)
    return db.transaction(
        lambda conn: _require_admin(conn, actor_email, bootstrap_emails),
        passthrough=(PermissionDenied, ValueError),
    )


def list_users(store, actor_email, bootstrap_emails=()):
    db = _store(store)
    def op(conn):
        _require_admin(conn, actor_email, bootstrap_emails)
        return [dict(row) for row in conn.execute(select(users).order_by(users.c.email)).mappings()]
    return db.transaction(op, passthrough=(PermissionDenied, ValueError))


def add_users(store, actor_email, text, bootstrap_emails=()):
    db = _store(store)
    def op(conn):
        actor = _require_admin(conn, actor_email, bootstrap_emails)
        setting = conn.execute(
            select(app_settings.c.value_json).where(app_settings.c.name == "defaults")
        ).scalar_one_or_none()
        defaults = (
            json.loads(setting)
            if setting
            else {"key_policy": "student", "monthly_token_quota": 200000}
        )
        added, already, invalid = [], [], []
        for raw in re.split(r"[\s,]+", str(text)):
            if not raw:
                continue
            try:
                email = clean_email(raw)
            except StoreError:
                invalid.append(raw)
                continue
            exists = conn.execute(select(users.c.email).where(users.c.email == email)).scalar_one_or_none()
            if exists:
                already.append(email)
                continue
            now = now_text()
            conn.execute(insert(users).values(
                email=email, name="", role="student", status="active", expires_at=None,
                key_policy=defaults["key_policy"], monthly_token_quota=defaults["monthly_token_quota"],
                sessions_revoked_before=0, created_at=now, updated_at=now,
            ))
            added.append(email)
        if added:
            _audit(conn, actor, "add_users", ",".join(added), {"count": len(added)})
        return {"added": added, "already_listed": already, "invalid": invalid}
    return db.transaction(op, passthrough=(PermissionDenied, ValueError))


def update_user(store, actor_email, email, bootstrap_emails=(), **changes):
    db = _store(store)
    target = clean_email(email)
    allowed = {"name", "role", "status", "expires_at", "key_policy", "monthly_token_quota"}
    if set(changes) - allowed:
        raise ValueError("unknown field")
    def op(conn):
        actor = _require_admin(conn, actor_email, bootstrap_emails)
        row = conn.execute(select(users).where(users.c.email == target)).mappings().first()
        if not row:
            raise StoreError("not_found")
        candidate = {**dict(row), **changes}
        if candidate["role"] not in {"student", "admin"}:
            raise ValueError("invalid role")
        if candidate["status"] not in {"active", "suspended"}:
            raise ValueError("invalid status")
        if candidate["key_policy"] not in {"student", "owner"}:
            raise ValueError("invalid key policy")
        quota = candidate["monthly_token_quota"]
        if isinstance(quota, bool) or not isinstance(quota, int) or quota < 0:
            raise ValueError("invalid quota")
        if candidate["expires_at"] is not None:
            if not isinstance(candidate["expires_at"], str) or not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}", candidate["expires_at"]
            ):
                raise ValueError("invalid expiry date")
            date.fromisoformat(candidate["expires_at"])
        if not isinstance(candidate["name"], str) or len(candidate["name"]) > 200:
            raise ValueError("invalid name")
        bootstrap = target in _bootstrap_emails(bootstrap_emails)
        loses_access = (
            candidate["role"] != "admin"
            or candidate["status"] != "active"
            or candidate["expires_at"] is not None
        )
        if bootstrap and loses_access:
            raise PermissionDenied("bootstrap admin protected")
        if target == actor and loses_access:
            raise PermissionDenied("cannot remove own admin access")
        fields = {**changes, "updated_at": now_text()}
        conn.execute(update(users).where(users.c.email == target).values(**fields))
        _audit(conn, actor, "update_user", target, changes)
        return dict(conn.execute(select(users).where(users.c.email == target)).mappings().one())
    return db.transaction(op, passthrough=(PermissionDenied, ValueError))


def remove_user(store, actor_email, email, bootstrap_emails=()):
    db = _store(store)
    target = clean_email(email)
    def op(conn):
        actor = _require_admin(conn, actor_email, bootstrap_emails)
        if target == actor or target in _bootstrap_emails(bootstrap_emails):
            raise PermissionDenied("bootstrap admin protected")
        user_query = select(users.c.email).where(users.c.email == target)
        if conn.dialect.name == "postgresql":
            user_query = user_query.with_for_update()
        if conn.execute(user_query).scalar_one_or_none() is None:
            raise StoreError("not_found")
        # Lock order is user then session, matching claims and sign-out-everywhere.
        # Projects, practice, and usage remain so re-adding restores access.
        conn.execute(delete(sessions).where(sessions.c.email == target))
        conn.execute(delete(users).where(users.c.email == target))
        _audit(conn, actor, "remove_user", target)
    db.transaction(op, passthrough=(PermissionDenied, ValueError))


def sign_out_everywhere(store, actor_email, email, bootstrap_emails=()):
    db = _store(store)
    target = clean_email(email)
    def op(conn):
        actor = _require_admin(conn, actor_email, bootstrap_emails)
        found = conn.execute(select(users.c.email).where(users.c.email == target)).scalar_one_or_none()
        if not found:
            raise StoreError("not_found")
        conn.execute(update(users).where(users.c.email == target).values(
            sessions_revoked_before=int(datetime.now(UTC).timestamp()), updated_at=now_text()
        ))
        conn.execute(delete(sessions).where(sessions.c.email == target))
        _audit(conn, actor, "sign_out_everywhere", target)
    db.transaction(op, passthrough=(PermissionDenied, ValueError))


def list_sessions(store, actor_email, bootstrap_emails=()):
    db = _store(store)
    _require_actor(db, actor_email, bootstrap_emails)
    return db.list_sessions()


def get_settings(store, actor_email, bootstrap_emails=()):
    db = _store(store)
    _require_actor(db, actor_email, bootstrap_emails)
    result = {}
    for name in ("maintenance", "defaults"):
        row = db.get_setting(name)
        result[name] = json.loads(row["value_json"]) if row else None
    return result


def set_maintenance(store, actor_email, on, message, bootstrap_emails=()):
    if not isinstance(on, bool) or not isinstance(message, str) or len(message) > 300:
        raise ValueError("invalid maintenance setting")
    _set_setting(store, actor_email, "maintenance", {"on": on, "message": message}, bootstrap_emails)


def set_defaults(store, actor_email, key_policy, quota, bootstrap_emails=()):
    if key_policy not in {"student", "owner"}:
        raise ValueError("invalid key policy")
    if isinstance(quota, bool) or not isinstance(quota, int) or quota < 0:
        raise ValueError("invalid quota")
    _set_setting(
        store,
        actor_email,
        "defaults",
        {"key_policy": key_policy, "monthly_token_quota": quota},
        bootstrap_emails,
    )


def _set_setting(store, actor_email, name, value, bootstrap_emails):
    db = _store(store)
    def op(conn):
        actor = _require_admin(conn, actor_email, bootstrap_emails)
        row = {"name": name, "value_json": json.dumps(value), "updated_at": now_text()}
        if conn.execute(select(app_settings.c.name).where(app_settings.c.name == name)).first():
            fields = {key: value for key, value in row.items() if key != "name"}
            conn.execute(update(app_settings).where(app_settings.c.name == name).values(**fields))
        else:
            conn.execute(insert(app_settings).values(**row))
        _audit(conn, actor, f"set_{name}", name, value)
    db.transaction(op, passthrough=(PermissionDenied, ValueError))


def list_audit(store, actor_email, limit=100, bootstrap_emails=()):
    db = _store(store)
    _require_actor(db, actor_email, bootstrap_emails)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValueError("invalid limit")
    return db.list_audit(limit)


def month_usage(store, actor_or_self, email, bootstrap_emails=()):
    db = _store(store)
    actor, target = clean_email(actor_or_self), clean_email(email)
    if actor != target:
        _require_actor(db, actor, bootstrap_emails)
    month = datetime.now(UTC).strftime("%Y-%m")
    result = {
        "owner": {"input_tokens": 0, "output_tokens": 0},
        "student": {"input_tokens": 0, "output_tokens": 0},
    }
    for row in db.list_usage(email=target, month=month):
        part = result[row["key_source"]]
        part["input_tokens"] += row["input_tokens"]
        part["output_tokens"] += row["output_tokens"]
    return result


def _require_actor(db, actor_email, bootstrap_emails):
    return db.transaction(
        lambda conn: _require_admin(conn, actor_email, bootstrap_emails),
        passthrough=(PermissionDenied, ValueError),
    )
