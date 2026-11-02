"""Opt-in integration checks against a disposable PostgreSQL database ending in test."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.engine import make_url

ADMIN = "teacher@example.edu"
LIVE_STATE_NAME = "prefs"
_ALLOWED_PG_QUERY_KEYS = {"host", "port", "sslmode", "user", "password"}


def _safe_test_url(raw):
    """Return a parsed URL only when its effective database is clearly disposable."""
    try:
        url = make_url(raw)
    except Exception:
        return None
    if not (url.database or "").endswith("test"):
        return None
    if set(url.query) - _ALLOWED_PG_QUERY_KEYS:
        return None
    return url


@pytest.fixture
def pg(monkeypatch):
    from mentor.config import load_config
    from mentor.hosted.accounts import AccountStore
    from mentor.storage.backend import StoreError
    from mentor.storage.migrations import migrate, schema_meta
    from mentor.storage.sql_store import make_engine, metadata

    url = os.environ.get("MENTOR_TEST_PG_URL")
    if not url:
        pytest.skip("set MENTOR_TEST_PG_URL to opt in to live PostgreSQL tests")
    parsed_url = _safe_test_url(url)
    if parsed_url is None:
        pytest.skip("live tests require a database ending in 'test' and no database/service overrides")

    # Check the server's effective database before make_engine runs migrations.
    import psycopg

    conninfo = parsed_url.set(drivername="postgresql").render_as_string(hide_password=False)
    try:
        with psycopg.connect(conninfo, connect_timeout=5) as connection:
            effective_database = connection.execute("SELECT current_database()").fetchone()[0]
    except Exception as exc:
        pytest.skip(f"could not verify MENTOR_TEST_PG_URL database: {exc.__class__.__name__}")
    if not effective_database.endswith("test"):
        pytest.skip("connected PostgreSQL database name does not end with 'test'")

    engine = make_engine(url)
    # This suite owns the app schema in this disposable test database.
    metadata.drop_all(engine, checkfirst=True)
    schema_meta.drop(engine, checkfirst=True)
    migrate(engine)
    yield engine, load_config().storage, AccountStore(engine), StoreError
    engine.dispose()


@pytest.mark.parametrize(
    ("url", "accepted"),
    [
        ("postgresql://u:p@db/mentor_test", True),
        ("postgresql://u:p@db/mentor_test?dbname=prod", False),
        ("postgresql://u:p@db/mentor_test?service=x", False),
        ("postgresql://u:p@db/mentor", False),
        ("postgresql://u:p@/mentor_test?host=/run/postgresql", True),
    ],
)
def test_test_database_url_guard_without_postgres(url, accepted):
    assert (_safe_test_url(url) is not None) is accepted


def test_live_state_name_is_supported_without_postgres():
    from mentor.storage.backend import STATE_NAMES

    assert LIVE_STATE_NAME in STATE_NAMES


def put_user(accounts, email, *, cutoff=0, role="student"):
    from mentor.hosted.accounts import now_text

    now = now_text()
    accounts.put_user(
        {
            "email": email,
            "name": "Test account",
            "role": role,
            "status": "active",
            "expires_at": None,
            "key_policy": "student",
            "monthly_token_quota": 1000,
            "sessions_revoked_before": cutoff,
            "created_at": now,
            "updated_at": now,
        }
    )


def test_migrations_from_empty_are_current_and_idempotent(pg):
    from mentor.storage.migrations import migrate, schema_meta

    engine, _, _, _ = pg
    assert {"projects", "practice_attempts", "user_state", "schema_meta"} <= set(
        inspect(engine).get_table_names()
    )
    with engine.connect() as conn:
        assert conn.execute(
            select(schema_meta.c.value).where(schema_meta.c.name == "schema_version")
        ).scalar_one() == "2"
    migrate(engine)
    with engine.connect() as conn:
        assert conn.execute(
            select(schema_meta.c.value).where(schema_meta.c.name == "schema_version")
        ).scalar_one() == "2"


def test_sql_store_project_import_delete_and_user_state(pg):
    from mentor.models import Project
    from mentor.storage.sql_store import SqlStore

    engine, cfg, _, _ = pg
    store = SqlStore(engine, cfg)
    owner = f"student-{uuid4().hex[:8]}@example.edu"
    project = Project.new("Live database project")
    store.save_project(owner, project, "saved memory")
    assert store.load_project(owner, project.id)[0].name == project.name
    assert [item.id for item in store.list_projects(owner)] == [project.id]

    # A project import is a validated copy with a fresh ID, as the UI does.
    imported = Project.from_dict(project.to_dict())
    imported.id = uuid4().hex
    imported.name = "Imported project"
    store.save_project(owner, imported, "")
    assert len(store.list_projects(owner)) == 2
    prefs = {"ui_language": "vi", "guide_hint_hidden": True}
    store.save_state(owner, LIVE_STATE_NAME, prefs)
    assert store.load_state(owner, LIVE_STATE_NAME) == prefs
    store.delete_project(owner, imported.id)
    assert [item.id for item in store.list_projects(owner)] == [project.id]


def test_fenced_store_rejects_write_after_session_takeover(pg):
    from mentor.storage.fenced import FencedStore
    from mentor.storage.sql_store import SqlStore

    engine, cfg, accounts, StoreError = pg
    owner = f"fenced-{uuid4().hex[:8]}@example.edu"
    put_user(accounts, owner)
    initial_prefs = {"ui_language": "en", "guide_hint_hidden": False}
    sql_store = SqlStore(engine, cfg)
    sql_store.save_state(owner, LIVE_STATE_NAME, initial_prefs)
    assert accounts.claim_session(owner, "old-browser", 100, "Browser A", "a" * 16)
    store = FencedStore(sql_store, owner, "old-browser")
    assert accounts.claim_session(owner, "new-browser", 101, "Browser B", "b" * 16)
    with pytest.raises(StoreError, match="taken_over"):
        store.save_state(
            owner, LIVE_STATE_NAME, {"ui_language": "vi", "guide_hint_hidden": True}
        )
    assert sql_store.load_state(owner, LIVE_STATE_NAME) == initial_prefs


def test_account_claim_takeover_same_time_claim_and_revocation(pg):
    _, _, accounts, _ = pg
    owner = f"claim-{uuid4().hex[:8]}@example.edu"
    put_user(accounts, owner)
    assert accounts.claim_session(owner, "first", 100, "First", "a" * 16)
    assert accounts.claim_session(owner, "newer", 101, "Newer", "b" * 16)
    assert accounts.get_session(owner)["session_id"] == "newer"

    # A session can be recorded at the same iat when no prior session exists.
    other = f"same-iat-{uuid4().hex[:8]}@example.edu"
    put_user(accounts, other)
    assert accounts.claim_session(other, "same-time", 200, "Browser", "c" * 16)
    user = accounts.get_user(owner)
    user["sessions_revoked_before"] = 102
    accounts.put_user(user)
    assert not accounts.claim_session(owner, "revoked", 101, "Old login", "d" * 16)


def test_admin_mutations_audit_atomically_and_failure_rolls_back(pg, monkeypatch):
    from sqlalchemy import select

    from mentor.hosted import admin
    from mentor.hosted.tables import audit, users

    engine, _, accounts, StoreError = pg
    put_user(accounts, ADMIN, role="admin")
    target = f"learner-{uuid4().hex[:8]}@example.edu"
    result = admin.add_users(accounts, ADMIN, target, [ADMIN])
    assert result["added"] == [target]
    admin.update_user(accounts, ADMIN, target, [ADMIN], name="Learner", monthly_token_quota=900)
    assert accounts.get_user(target)["name"] == "Learner"
    admin.remove_user(accounts, ADMIN, target, [ADMIN])
    assert accounts.get_user(target) is None
    assert any(row["action"] == "remove_user" and row["target"] == target for row in accounts.list_audit())

    failed_target = f"rollback-{uuid4().hex[:8]}@example.edu"
    original_audit = admin._audit
    monkeypatch.setattr(admin, "_audit", lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError()))
    with pytest.raises(StoreError):
        admin.add_users(accounts, ADMIN, failed_target, [ADMIN])
    assert accounts.get_user(failed_target) is None
    monkeypatch.setattr(admin, "_audit", original_audit)
    with engine.connect() as conn:
        assert conn.execute(select(audit.c.target).where(audit.c.target == failed_target)).first() is None
        assert conn.execute(select(users.c.email).where(users.c.email == failed_target)).first() is None


def test_usage_report_and_month_edges(pg):
    from mentor.hosted import admin
    _, _, accounts, _ = pg
    put_user(accounts, ADMIN, role="admin")
    owner = f"usage-{uuid4().hex[:8]}@example.edu"
    put_user(accounts, owner)
    now = datetime.now(UTC)
    start = now.date().replace(day=1)
    previous_month_end = start - timedelta(days=1)
    rows = (
        (previous_month_end.isoformat() + "T23:59:59+00:00", 90, "owner"),
        (start.isoformat() + "T00:00:00+00:00", 10, "owner"),
        (now.date().isoformat() + "T12:00:00+00:00", 5, "student"),
    )
    for ts, tokens, source in rows:
        accounts.add_usage(
            {
                "email": owner,
                "ts": ts,
                "provider": "deepseek",
                "model": "deepseek-flash",
                "key_source": source,
                "input_tokens": tokens,
                "output_tokens": 2,
                "estimated": False,
                "ok": True,
                "error_kind": None,
            }
        )
    report = admin.usage_report(
        accounts,
        ADMIN,
        since=start,
        until=now.date(),
        email=owner,
        bootstrap_emails=[ADMIN],
    )
    assert sum(row["requests"] for row in report) == 2
    assert admin.month_usage_totals(accounts, ADMIN, [ADMIN])[owner] == 12


def test_concurrent_claims_leave_exactly_one_active_browser(pg):
    _, _, accounts, _ = pg
    owner = f"race-{uuid4().hex[:8]}@example.edu"
    put_user(accounts, owner)
    barrier = Barrier(2)

    def claim(session_id, iat):
        barrier.wait(timeout=10)
        return accounts.claim_session(owner, session_id, iat, session_id, session_id[0] * 16)

    with ThreadPoolExecutor(max_workers=2) as pool:
        claimed = pool.map(lambda pair: claim(*pair), (("browser-a", 300), ("browser-b", 301)))
        results = dict(zip(("browser-a", "browser-b"), claimed, strict=True))
    assert results["browser-b"]
    current = accounts.get_session(owner)
    assert current["session_id"] == "browser-b"
    assert current["login_iat"] == 301
    assert sum(accounts.owns_session(owner, session) for session in ("browser-a", "browser-b")) == 1
    assert accounts.owns_session(owner, "browser-b")
    assert not accounts.claim_session(owner, "browser-a-stale", 300, "Browser A", "c" * 16)
    assert accounts.get_session(owner)["session_id"] == "browser-b"
