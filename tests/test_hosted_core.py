from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, insert, inspect, select
from sqlalchemy.pool import StaticPool

from mentor.hosted import admin
from mentor.hosted.access import decide_access, decide_session, expiry_label
from mentor.hosted.accounts import AccountStore, now_text
from mentor.storage.backend import StoreError
from mentor.storage.migrations import migrate, schema_meta
from mentor.storage.sql_store import (
    configure_sqlite_engine,
    metadata,
    practice_attempts,
    projects,
    user_state,
)


def engine():
    result = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    return configure_sqlite_engine(result)


def scalar(db_engine, statement):
    with db_engine.connect() as connection:
        return connection.execute(statement).scalar_one()


def user(email, **extra):
    now = now_text()
    return {
        "email": email,
        "name": "",
        "role": "student",
        "status": "active",
        "expires_at": None,
        "key_policy": "student",
        "monthly_token_quota": 200000,
        "sessions_revoked_before": 0,
        "created_at": now,
        "updated_at": now,
        **extra,
    }


def test_access_and_session_decisions_cover_rules():
    assert decide_access(None, "a@b.c", [], date(2026, 1, 1)) == "not_listed"
    assert decide_access(None, "admin@b.c", ["ADMIN@B.C"], date.today()) == "allowed"
    assert decide_access({"status": "suspended"}, "a@b.c", [], date.today()) == "suspended"
    assert (
        decide_access({"status": "active", "expires_at": "2026-01-01"}, "a@b.c", [], date(2026, 1, 1))
        == "allowed"
    )
    assert (
        decide_access({"status": "active", "expires_at": "2025-12-31"}, "a@b.c", [], date(2026, 1, 1))
        == "expired"
    )
    row = {"session_id": "one", "login_iat": 10}
    assert decide_session(None, "one", 10, False, 0) == "claim"
    assert decide_session(row, "one", 10, True, 0) == "ok"
    assert decide_session(row, "two", 11, False, 0) == "claim"
    assert decide_session(row, "two", 10, False, 0) == "claim"
    assert decide_session(row, "two", 10, True, 0) == "taken_over"
    assert decide_session(row, "two", 9, True, 0) == "taken_over"
    assert decide_session(None, "two", 10, False, 10) == "signed_out"


@pytest.mark.parametrize("expires", ["not-a-date", 123, ""])
def test_malformed_access_expiry_fails_closed(expires):
    assert (
        decide_access(
            {"status": "active", "expires_at": expires},
            "student@example.edu",
            [],
            date(2026, 11, 2),
        )
        == "expired"
    )
    assert (
        decide_access(
            {"status": "active", "expires_at": expires},
            "admin@example.edu",
            ["admin@example.edu"],
            date(2026, 11, 2),
        )
        == "allowed"
    )


def test_absent_access_expiry_stays_allowed():
    assert (
        decide_access(
            {"status": "active", "expires_at": None},
            "student@example.edu",
            [],
            date(2026, 11, 2),
        )
        == "allowed"
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-11-02", "2026-11-02"),
        ("20261102", "2026-11-02"),
        ("invalid-expiry-marker", "—"),
        (None, "—"),
        (123, "—"),
    ],
)
def test_expiry_label_only_returns_normalized_date_or_placeholder(value, expected):
    assert expiry_label(value) == expected


def test_migration_fresh_and_stage7_upgrade_is_idempotent():
    db = engine()
    migrate(db)
    assert "users" in inspect(db).get_table_names()
    assert scalar(db, select(schema_meta.c.value).where(schema_meta.c.name == "schema_version")) == "2"
    legacy = engine()
    metadata.create_all(legacy, tables=[projects, practice_attempts, user_state])
    with legacy.begin() as conn:
        conn.execute(
            insert(projects).values(
                owner_email="local",
                id="a" * 32,
                name="Saved",
                stage_id="topic_gap",
                progress=1,
                data_json="{}",
                memory_md="",
                updated_at=now_text(),
            )
        )
        conn.execute(
            insert(practice_attempts).values(
                email="local", attempt_id="b" * 32, ts="2026-01-01T00:00:00+00:00",
                mode="drill", item_id="legacy-item", skill="contractions", score=80,
                passed=True, issue_kinds="[]", seconds=2.0,
            )
        )
        conn.execute(
            insert(user_state).values(email="local", name="gym_weak", value_json='{"kept":true}',
                                      updated_at=now_text())
        )
    migrate(legacy)
    migrate(legacy)
    assert scalar(legacy, select(projects.c.name)) == "Saved"
    assert scalar(legacy, select(practice_attempts.c.attempt_id)) == "b" * 32
    assert scalar(legacy, select(user_state.c.value_json)) == '{"kept":true}'
    assert "usage" in inspect(legacy).get_table_names()


def test_migration_refuses_newer_version():
    db = engine()
    schema_meta.create(db)
    with db.begin() as conn:
        conn.execute(insert(schema_meta).values(name="schema_version", value="99"))
    with pytest.raises(StoreError) as error:
        migrate(db)
    assert error.value.kind == "unavailable"


def test_admin_services_recheck_role_and_audit(monkeypatch):
    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("admin@example.edu", role="admin"))
    store.put_user(user("student@example.edu"))
    assert admin.add_users(store, "admin@example.edu", "new@example.edu, bad") == {
        "added": ["new@example.edu"],
        "already_listed": [],
        "invalid": ["bad"],
    }
    assert len(admin.list_audit(store, "admin@example.edu")) == 1
    assert admin.list_sessions(store, "admin@example.edu") == []
    for fn, _args in (
        (admin.list_users, ()),
        (admin.list_sessions, ()),
        (admin.get_settings, ()),
        (admin.list_audit, ()),
    ):
        with pytest.raises(admin.PermissionDenied):
            fn(store, "student@example.edu")
    with pytest.raises(admin.PermissionDenied):
        admin.list_users(store, "missing@example.edu")
    with pytest.raises(ValueError):
        admin.set_defaults(store, "admin@example.edu", "other", 4)


def test_metered_client_records_counts_without_message_text():
    from mentor.hosted.metering import MeteredClient

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)

    class FakeGuard:
        def check(self):
            return None

    class FakeClient:
        _on_usage = None
        cfg = type("Cfg", (), {"llm": type("LLM", (), {"model": "fake-model"})()})()

        def complete(self, messages, **kwargs):
            self._on_usage("fake-model", 7, 3, False)
            return "distinctive private reply"

    client = MeteredClient(
        FakeClient(),
        FakeGuard(),
        store,
        email="student@example.edu",
        provider="deepseek",
        key_source="student",
    )
    assert (
        client.complete([{"role": "user", "content": "distinctive private prompt"}])
        == "distinctive private reply"
    )
    rows = store.list_usage(email="student@example.edu")
    assert rows[0]["input_tokens"] == 7
    assert rows[0]["output_tokens"] == 3
    assert rows[0]["ok"] is True
    assert "distinctive" not in repr(rows[0])


def test_admin_protects_bootstrap_and_suspended_rows(monkeypatch):
    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("admin@example.edu", role="admin"))
    store.put_user(user("other-admin@example.edu", role="admin"))
    store.put_user(user("suspended@example.edu", role="admin", status="suspended"))
    with pytest.raises(admin.PermissionDenied):
        admin.require_admin(store, "suspended@example.edu", ["admin@example.edu"])
    with pytest.raises(admin.PermissionDenied):
        admin.remove_user(store, "admin@example.edu", "admin@example.edu", ["admin@example.edu"])
    with pytest.raises(admin.PermissionDenied):
        admin.update_user(
            store, "admin@example.edu", "admin@example.edu", ["admin@example.edu"], status="suspended"
        )
    with pytest.raises(admin.PermissionDenied):
        admin.update_user(
            store, "admin@example.edu", "admin@example.edu", ["admin@example.edu"], expires_at="2026-12-31"
        )
    with pytest.raises(admin.PermissionDenied):
        admin.update_user(
            store,
            "other-admin@example.edu",
            "admin@example.edu",
            ["admin@example.edu"],
            role="student",
        )
    with pytest.raises(admin.PermissionDenied):
        admin.remove_user(store, "other-admin@example.edu", "admin@example.edu", ["admin@example.edu"])


def test_deploy_config_defaults_override_and_validation(tmp_path):
    from mentor.config import ConfigError, effective_config, load_config

    root = __import__("pathlib").Path(__file__).resolve().parents[1]
    path = tmp_path / "config.toml"
    path.write_text((root / "config.toml").read_text(encoding="utf-8"), encoding="utf-8")
    local = load_config(path)
    assert local.deploy.mode == "local"
    hosted = effective_config(local, {"deploy": {"mode": "hosted"}})
    assert hosted.storage.backend == "sql"
    assert local.storage.backend == "file"
    with pytest.raises(ConfigError, match="Invalid deploy mode"):
        effective_config(local, {"deploy": {"mode": "remote"}})
    config_text = path.read_text(encoding="utf-8")
    for old, new in (
        ("rate_limit_per_minute = 20", "rate_limit_per_minute = 0"),
        ('default_key_policy = "student"', 'default_key_policy = "other"'),
        ("access_recheck_seconds = 30", "access_recheck_seconds = -1"),
        ("session_touch_seconds = 60", "session_touch_seconds = 0"),
        ("rate_limit_per_minute = 20", 'rate_limit_per_minute = "20"'),
        ("default_monthly_token_quota = 200000", 'default_monthly_token_quota = "0"'),
        ("session_touch_seconds = 60", "session_touch_seconds = true"),
    ):
        path.write_text(config_text.replace(old, new), encoding="utf-8")
        with pytest.raises(ConfigError):
            load_config(path)
    for mode in ([], {}, None, 4):
        with pytest.raises(ConfigError, match="Invalid deploy mode; expected local or hosted"):
            effective_config(local, {"deploy": {"mode": mode}})
    path.write_text(
        config_text.replace("default_monthly_token_quota = 200000", "default_monthly_token_quota = 0")
        .replace("access_recheck_seconds = 30", "access_recheck_seconds = 0"),
        encoding="utf-8",
    )
    assert load_config(path).deploy.default_monthly_token_quota == 0
    assert load_config(path).deploy.access_recheck_seconds == 0


def test_hosted_signed_out_gate_stops_before_storage(raw_app, monkeypatch):
    import os

    import mentor.hosted.gate as gate
    import mentor.hosted.identity as identity
    import mentor.hosted.secrets as hosted_secrets
    import mentor.ui.persistence as persistence

    monkeypatch.setattr(hosted_secrets, "secret_section", lambda name, source=None: {})
    monkeypatch.setattr(identity, "current_identity", lambda: None)
    monkeypatch.setattr(
        persistence, "get_stores", lambda cfg: pytest.fail("storage must not open before login")
    )
    monkeypatch.setattr(
        persistence, "start_session", lambda cfg: pytest.fail("session must not start before login")
    )
    monkeypatch.setattr(
        persistence, "autosave", lambda cfg: pytest.fail("autosave must not run before login")
    )
    monkeypatch.setattr(gate, "current_identity", lambda: None)
    config_path = __import__("pathlib").Path(os.environ["MENTOR_CONFIG"])
    config_text = config_path.read_text(encoding="utf-8").replace('mode = "local"', 'mode = "hosted"')
    config_path.write_text(config_text, encoding="utf-8")
    app_path = __import__("pathlib").Path(__file__).resolve().parents[1] / "app.py"
    app = raw_app.from_file(app_path).run()
    assert not app.exception
    assert any("Sign-in is not set up yet" in item.value for item in app.error)
    assert not app.sidebar.button


def test_quota_guard_blocks_owner_before_provider_and_ignores_student_quota(monkeypatch):
    from types import SimpleNamespace

    import streamlit as st

    from mentor.hosted.metering import LLMQuotaError, MeteredClient, UsageGuard
    from mentor.llm.client import LLMHostedSessionError

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    store.claim_session("student@example.edu", "session", 100, "Chrome · Linux", "a" * 16)
    store.add_usage(
        {
            "email": "student@example.edu",
            "ts": now_text(),
            "provider": "deepseek",
            "model": "model",
            "key_source": "owner",
            "input_tokens": 5,
            "output_tokens": 0,
            "estimated": False,
            "ok": True,
            "error_kind": None,
        }
    )
    cfg = SimpleNamespace(deploy=SimpleNamespace(mode="hosted", rate_limit_per_minute=20))
    monkeypatch.setattr(st, "session_state", {"_hosted_key_policy": "owner", "_hosted_quota": 5})
    import mentor.hosted.authorization as authorization
    monkeypatch.setattr(
        authorization,
        "authorize",
        lambda _cfg, **_kwargs: authorization.Decision(
            "ok",
            "student@example.edu",
            user("student@example.edu", key_policy=st.session_state["_hosted_key_policy"]),
        ),
    )

    class FakeClient:
        calls = 0

        def complete(self, messages):
            self.calls += 1
            return "reply"

    inner = FakeClient()
    guard = UsageGuard(cfg, store, "student@example.edu", "session")
    client = MeteredClient(
        inner, guard, store, email="student@example.edu", provider="deepseek", key_source="owner"
    )
    with pytest.raises(LLMQuotaError):
        client.complete([{"role": "user", "content": "prompt"}])
    assert inner.calls == 0
    st.session_state["_hosted_key_policy"] = "student"
    with pytest.raises(LLMHostedSessionError):
        client.complete([{"role": "user", "content": "prompt"}])
    assert inner.calls == 0
    student_client = MeteredClient(
        inner, guard, store, email="student@example.edu", provider="deepseek", key_source="student"
    )
    assert student_client.complete([{"role": "user", "content": "prompt"}]) == "reply"


def test_session_keys_are_policy_scoped_and_never_fall_back(monkeypatch):
    import streamlit as st

    from mentor.hosted import keys

    monkeypatch.setattr(keys, "secret_section", lambda name: {"deepseek": "owner-secret"})
    monkeypatch.setattr(
        st,
        "session_state",
        {"_session_api_keys": {"deepseek": "student-secret"}, "_hosted_key_policy": "student"},
    )
    assert keys.resolve_key(None, "deepseek") == "student-secret"
    assert keys.resolve_key(None, "anthropic") is None
    st.session_state["_hosted_key_policy"] = "owner"
    assert keys.resolve_key(None, "deepseek") == "owner-secret"
    assert keys.resolve_key(None, "anthropic") is None


def test_metered_stream_closed_early_estimates_and_logs_errors():
    from mentor.hosted.metering import MeteredClient
    from mentor.llm.client import LLMError

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)

    class FakeGuard:
        def check(self):
            return None

    class FakeClient:
        _on_usage = None
        cfg = type("Cfg", (), {"llm": type("LLM", (), {"model": "fake-model"})()})()

        def stream_chat(self, messages):
            yield "distinctive partial reply"
            raise LLMError("error.generic")

    client = MeteredClient(
        FakeClient(),
        FakeGuard(),
        store,
        email="student@example.edu",
        provider="deepseek",
        key_source="student",
    )
    stream = client.stream_chat([{"role": "user", "content": "distinctive private prompt"}])
    assert next(stream) == "distinctive partial reply"
    stream.close()
    early = store.list_usage(email="student@example.edu")[0]
    assert early["estimated"] is True
    assert early["ok"] is False
    assert early["output_tokens"] > 0
    assert "distinctive" not in repr(early)
    with pytest.raises(LLMError):
        list(client.stream_chat([{"role": "user", "content": "another private prompt"}]))
    failed = store.list_usage(email="student@example.edu")[-1]
    assert failed["ok"] is False
    assert failed["error_kind"] == "LLMError"


def _hosted_test_app(
    raw_app, monkeypatch, database_url, email, login_iat=100, admin_emails=(), auth=True, session_id=None
):
    from pathlib import Path
    from types import SimpleNamespace

    import mentor.hosted.authorization as authorization
    import mentor.hosted.gate as gate

    identity = SimpleNamespace(email=email, name="Test User", login_iat=login_iat)
    monkeypatch.setattr(gate, "current_identity", lambda: identity)
    monkeypatch.setattr(gate, "current_session_id", lambda: session_id or "session-" + email)
    monkeypatch.setattr(gate, "user_agent_info", lambda: ("Chrome · Linux", "a" * 16))
    monkeypatch.setattr(
        authorization,
        "secret_section",
        lambda name: {"emails": list(admin_emails)} if name == "admin" else {},
    )
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = raw_app.from_file(app_path)
    app.secrets = {
        "deploy": {"mode": "hosted"},
        "database": {"url": database_url},
        "admin": {"emails": list(admin_emails)},
        **({"auth": {"redirect_uri": "https://example.test"}} if auth else {}),
    }
    return app


def test_hosted_gate_blocks_access_reasons_without_starting_persistence(raw_app, monkeypatch, tmp_path):
    import mentor.ui.persistence as persistence

    db_url = f"sqlite:///{tmp_path / 'gate.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("suspended@example.edu", status="suspended"))
    store.put_user(user("expired@example.edu", expires_at="2026-11-01"))
    monkeypatch.setattr(persistence, "start_session", lambda cfg: pytest.fail("blocked gate started session"))
    monkeypatch.setattr(persistence, "autosave", lambda cfg: pytest.fail("blocked gate autosaved"))
    for email, expected in (
        ("missing@example.edu", "not on the access list"),
        ("suspended@example.edu", "suspended"),
        ("expired@example.edu", "Access ended"),
    ):
        app = _hosted_test_app(raw_app, monkeypatch, db_url, email).run()
        assert not app.exception
        assert any(expected in item.value for item in app.markdown)
        assert not app.sidebar.button


@pytest.mark.parametrize(
    ("email", "role", "admin_emails"),
    [
        ("admin@example.edu", "admin", ()),
        ("student@example.edu", "student", ()),
    ],
)
def test_malformed_expiry_shows_safe_expired_card_without_starting_app_data(
    raw_app, monkeypatch, tmp_path, email, role, admin_emails
):
    import mentor.ui.persistence as persistence

    db_url = f"sqlite:///{tmp_path / (role + '-bad-expiry.db')}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user(email, role=role, expires_at="not-a-date"))
    monkeypatch.setattr(
        persistence, "start_session", lambda _cfg: pytest.fail("expired access reached app data")
    )
    monkeypatch.setattr(
        persistence, "autosave", lambda _cfg: pytest.fail("expired access reached autosave")
    )
    app = _hosted_test_app(raw_app, monkeypatch, db_url, email, admin_emails=admin_emails).run()
    assert not app.exception
    assert any("Access ended on —." in item.value for item in app.markdown)


def test_bootstrap_admin_with_malformed_expiry_remains_allowed(raw_app, monkeypatch, tmp_path):
    db_url = f"sqlite:///{tmp_path / 'bootstrap-bad-expiry.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("admin@example.edu", role="admin", expires_at="not-a-date"))
    app = _hosted_test_app(
        raw_app, monkeypatch, db_url, "admin@example.edu", admin_emails=("admin@example.edu",)
    ).run()
    assert not app.exception
    assert "project" in app.session_state
    assert store.get_user("admin@example.edu")["expires_at"] is None


def test_cached_admin_with_malformed_expiry_is_denied_and_usage_error_is_safe(
    raw_app, monkeypatch, tmp_path
):
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    import streamlit as st

    import mentor.hosted.authorization as authorization
    from mentor.config import load_config
    from mentor.hosted.metering import LLMAccessError, UsageGuard

    db_url = f"sqlite:///{tmp_path / 'cached-admin-bad-expiry.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    email = "admin@example.edu"
    marker = "raw-invalid-expiry-marker"
    future = (datetime.now(UTC).date() + timedelta(days=7)).isoformat()
    store.put_user(user(email, role="admin", expires_at=future))

    app = _hosted_test_app(raw_app, monkeypatch, db_url, email).run()
    assert not app.exception
    assert app.session_state["_hosted_cached_row"]["expires_at"] == future

    store.put_user(user(email, role="admin", expires_at=marker))
    app.switch_page("mentor/pages/admin.py").run()
    assert not app.exception
    assert any("Admins only" in item.value for item in app.error)
    visible = " ".join(
        item.value
        for group in (
            app.title,
            app.header,
            app.subheader,
            app.markdown,
            app.caption,
            app.info,
            app.error,
            app.warning,
            app.success,
            app.text,
            app.code,
        )
        for item in group
        if isinstance(item.value, str)
    )
    assert marker not in visible

    state = dict(app.session_state)
    monkeypatch.setattr(st, "session_state", state)
    monkeypatch.setattr(authorization, "_account_store", lambda _cfg: store)
    cfg = replace(
        load_config(),
        deploy=replace(load_config().deploy, mode="hosted", access_recheck_seconds=60),
    )
    guard = UsageGuard(cfg, store, email, "session-" + email)
    with pytest.raises(LLMAccessError) as raised:
        guard.check(fresh=True)
    assert "—" in str(raised.value)
    assert marker not in str(raised.value)


def test_invalid_last_seen_is_touched_and_page_renders(raw_app, monkeypatch, tmp_path):
    from mentor.hosted.tables import sessions

    db_url = f"sqlite:///{tmp_path / 'bad-last-seen.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    email = "student@example.edu"
    store.put_user(user(email))
    session_id = "session-" + email
    store.claim_session(email, session_id, 100, "Chrome", "a" * 16)
    store._update(sessions, sessions.c.email == email, {"last_seen": "not-a-timestamp"})

    app = _hosted_test_app(raw_app, monkeypatch, db_url, email).run()
    assert not app.exception
    touched = store.get_session(email)
    parsed = datetime.fromisoformat(touched["last_seen"])
    assert parsed.tzinfo is not None and parsed.utcoffset().total_seconds() == 0
    assert "project" in app.session_state


def test_naive_last_seen_is_assumed_utc_without_crashing(raw_app, monkeypatch, tmp_path):
    from datetime import UTC, datetime

    from mentor.hosted.tables import sessions

    db_url = f"sqlite:///{tmp_path / 'naive-last-seen.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    email = "student@example.edu"
    store.put_user(user(email))
    store.claim_session(email, "session-" + email, 100, "Chrome", "a" * 16)
    naive_now = datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds")
    store._update(sessions, sessions.c.email == email, {"last_seen": naive_now})

    app = _hosted_test_app(raw_app, monkeypatch, db_url, email).run()
    assert not app.exception
    assert "project" in app.session_state


def test_last_seen_parser_treats_null_as_stale():
    from mentor.hosted.authorization import _parse_last_seen

    assert _parse_last_seen(None) is None


def test_hosted_gate_allows_today_and_repairs_bootstrap_without_resetting_revocation(
    raw_app, monkeypatch, tmp_path
):
    from datetime import UTC, datetime

    db_url = f"sqlite:///{tmp_path / 'today.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    today = datetime.now(UTC).date().isoformat()
    store.put_user(user("today@example.edu", expires_at=today))
    app = _hosted_test_app(raw_app, monkeypatch, db_url, "today@example.edu").run()
    assert not app.exception
    assert store.get_user("today@example.edu") is not None
    assert "project" in app.session_state
    assert app.session_state["_storage_owner"] == "today@example.edu"
    assert scalar(
        db_engine,
        select(projects.c.owner_email).where(projects.c.owner_email == "today@example.edu"),
    ) == "today@example.edu"

    store.put_user(
        user("admin@example.edu", sessions_revoked_before=123456, name="Stored name", monthly_token_quota=17)
    )
    app2 = _hosted_test_app(
        raw_app, monkeypatch, db_url, "admin@example.edu", login_iat=1, admin_emails=["admin@example.edu"]
    ).run()
    assert not app2.exception
    row = store.get_user("admin@example.edu")
    assert row["role"] == "admin" and row["status"] == "active" and row["expires_at"] is None
    assert row["sessions_revoked_before"] == 123456
    assert row["name"] == "Stored name" and row["monthly_token_quota"] == 17
    assert row["key_policy"] == "student"


def test_hosted_gate_missing_auth_and_maintenance_are_plain_text(raw_app, monkeypatch, tmp_path):
    import mentor.ui.persistence as persistence

    db_url = f"sqlite:///{tmp_path / 'maintenance.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    store.set_setting("maintenance", '{"on":true,"message":"<script>keep out</script> **plain**"}')
    monkeypatch.setattr(persistence, "start_session", lambda cfg: pytest.fail("maintenance started session"))
    monkeypatch.setattr(persistence, "autosave", lambda cfg: pytest.fail("maintenance autosaved"))
    app = _hosted_test_app(raw_app, monkeypatch, db_url, "student@example.edu").run()
    assert not app.exception
    assert any("<script>keep out</script> **plain**" in item.value for item in app.text)
    assert not app.sidebar.button


def test_hosted_client_requires_verified_session_context():
    from types import SimpleNamespace

    import streamlit as st

    from mentor.llm.client import LLMHostedSessionError
    from mentor.ui.llm_session import get_session_client

    cfg = SimpleNamespace(deploy=SimpleNamespace(mode="hosted"), llm=SimpleNamespace(provider="deepseek"))
    st.session_state.clear()
    st.session_state["chat_client"] = object()
    with pytest.raises(LLMHostedSessionError):
        get_session_client(
            cfg,
            factory=lambda *args: pytest.fail("provider should not be created"),
            revision_getter=lambda: 0,
        )


def test_admin_every_public_service_rechecks_actor(tmp_path):
    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    calls = [
        lambda actor: admin.require_admin(store, actor),
        lambda actor: admin.list_users(store, actor),
        lambda actor: admin.add_users(store, actor, "a@example.edu"),
        lambda actor: admin.update_user(store, actor, "student@example.edu", name="New"),
        lambda actor: admin.remove_user(store, actor, "student@example.edu"),
        lambda actor: admin.sign_out_everywhere(store, actor, "student@example.edu"),
        lambda actor: admin.list_sessions(store, actor),
        lambda actor: admin.get_settings(store, actor),
        lambda actor: admin.set_maintenance(store, actor, True, "message"),
        lambda actor: admin.set_defaults(store, actor, "owner", 1),
        lambda actor: admin.list_audit(store, actor),
        lambda actor: admin.month_usage(store, actor, "other@example.edu"),
    ]
    for actor in ("student@example.edu", "unknown@example.edu"):
        for call in calls:
            with pytest.raises(admin.PermissionDenied):
                call(actor)
    store.put_user(user("inactive-admin@example.edu", role="admin", status="suspended"))
    for call in calls:
        with pytest.raises(admin.PermissionDenied):
            call("inactive-admin@example.edu")


def test_admin_bulk_defaults_validation_and_audit_privacy():
    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("admin@example.edu", role="admin"))
    store.set_setting("defaults", '{"key_policy":"owner","monthly_token_quota":44}')
    result = admin.add_users(store, "admin@example.edu", "a@example.edu, b@example.edu\na@example.edu bad")
    assert result == {
        "added": ["a@example.edu", "b@example.edu"],
        "already_listed": ["a@example.edu"],
        "invalid": ["bad"],
    }
    assert store.get_user("b@example.edu")["key_policy"] == "owner"
    with pytest.raises(ValueError):
        admin.update_user(store, "admin@example.edu", "a@example.edu", monthly_token_quota=-1)
    with pytest.raises(ValueError):
        admin.update_user(store, "admin@example.edu", "a@example.edu", expires_at="yesterday")
    admin.set_maintenance(store, "admin@example.edu", True, "ok")
    admin.update_user(store, "admin@example.edu", "b@example.edu", name="Roster name")
    admin.set_defaults(store, "admin@example.edu", "student", 30)
    admin.remove_user(store, "admin@example.edu", "b@example.edu")
    rows = store.list_audit()
    assert len(rows) == 5
    assert {row["action"] for row in rows} == {
        "add_users", "set_maintenance", "update_user", "set_defaults", "remove_user"
    }
    assert all(
        "api_key" not in row["detail"] and "distinctive student writing" not in row["detail"]
        for row in rows
    )


def test_admin_rejects_remaining_enum_type_and_bound_errors():
    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("admin@example.edu", role="admin"))
    store.put_user(user("student@example.edu"))

    for change in (
        {"role": "teacher"}, {"status": "paused"}, {"key_policy": "shared"},
        {"monthly_token_quota": True}, {"expires_at": "2026-02-30"}, {"name": None},
    ):
        with pytest.raises(ValueError):
            admin.update_user(store, "admin@example.edu", "student@example.edu", **change)
    for policy, quota in (("shared", 10), ("owner", True), ("owner", -1)):
        with pytest.raises(ValueError):
            admin.set_defaults(store, "admin@example.edu", policy, quota)
    for enabled, message in (("yes", "message"), (True, "x" * 301)):
        with pytest.raises(ValueError):
            admin.set_maintenance(store, "admin@example.edu", enabled, message)
    for limit in (False, 0, 1001):
        with pytest.raises(ValueError):
            admin.list_audit(store, "admin@example.edu", limit=limit)


def test_bootstrap_admin_without_row_is_created(raw_app, monkeypatch, tmp_path):
    db_url = f"sqlite:///{tmp_path / 'bootstrap-new.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    app = _hosted_test_app(
        raw_app,
        monkeypatch,
        db_url,
        "fresh-admin@example.edu",
        login_iat=1000,
        admin_emails=["fresh-admin@example.edu"],
    ).run()
    assert not app.exception
    assert store.get_user("fresh-admin@example.edu")["role"] == "admin"


def test_takeover_newer_login_and_signout_everywhere_survive_bootstrap_repair(raw_app, monkeypatch, tmp_path):
    db_url = f"sqlite:///{tmp_path / 'takeover.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    first = _hosted_test_app(
        raw_app, monkeypatch, db_url, "student@example.edu", login_iat=100, session_id="first"
    ).run()
    assert not first.exception
    second = _hosted_test_app(
        raw_app, monkeypatch, db_url, "student@example.edu", login_iat=101, session_id="second"
    ).run()
    assert not second.exception
    second.session_state.project.name = "Distinctive second-session save"
    second.run()
    assert not second.exception
    assert scalar(
        db_engine,
        select(projects.c.name).where(projects.c.owner_email == "student@example.edu"),
    ) == "Distinctive second-session save"
    from types import SimpleNamespace

    import mentor.hosted.gate as gate

    monkeypatch.setattr(
        gate,
        "current_identity",
        lambda: SimpleNamespace(email="student@example.edu", name="Test User", login_iat=100),
    )
    monkeypatch.setattr(gate, "current_session_id", lambda: "first")
    first.session_state.project.name = "stale first-device edit"
    first.run()
    assert not first.exception
    assert any("another device" in item.value for item in first.title)
    assert scalar(
        db_engine,
        select(projects.c.name).where(projects.c.owner_email == "student@example.edu"),
    ) == "Distinctive second-session save"

    admin_email = "root@example.edu"
    store.put_user(user(admin_email, role="admin"))
    admin.sign_out_everywhere(store, admin_email, admin_email, [admin_email])
    old_iat = store.get_user(admin_email)["sessions_revoked_before"] - 10
    blocked = _hosted_test_app(
        raw_app,
        monkeypatch,
        db_url,
        admin_email,
        login_iat=old_iat,
        admin_emails=[admin_email],
        session_id="old-admin",
    ).run()
    assert not blocked.exception
    assert any("signed out" in item.value for item in blocked.title)
    assert store.get_user(admin_email)["sessions_revoked_before"] == old_iat + 10


def test_same_iat_fresh_browser_can_claim_session():
    old = {"session_id": "cookie", "login_iat": 500}
    assert decide_session(old, "new-browser", 500, False, 0) == "claim"


def test_admin_self_protection_and_signout_audit():
    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("admin@example.edu", role="admin"))
    store.put_user(user("student@example.edu"))
    store.claim_session("student@example.edu", "browser", 2, "Chrome", "f" * 16)
    admin.sign_out_everywhere(store, "admin@example.edu", "student@example.edu")
    with pytest.raises(admin.PermissionDenied):
        admin.remove_user(store, "admin@example.edu", "admin@example.edu")
    with pytest.raises(admin.PermissionDenied):
        admin.update_user(store, "admin@example.edu", "admin@example.edu", status="suspended")
    assert store.get_session("student@example.edu") is None
    assert store.get_user("student@example.edu") is not None
    assert store.list_audit()[-1]["action"] == "sign_out_everywhere"


def test_same_iat_second_apptest_claims_one_device_row(raw_app, monkeypatch, tmp_path):
    db_url = f"sqlite:///{tmp_path / 'same-iat.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    first = _hosted_test_app(
        raw_app, monkeypatch, db_url, "student@example.edu", login_iat=500, session_id="first"
    ).run()
    assert not first.exception
    second = _hosted_test_app(
        raw_app, monkeypatch, db_url, "student@example.edu", login_iat=500, session_id="fresh"
    ).run()
    assert not second.exception
    assert store.get_session("student@example.edu")["session_id"] == "fresh"


def test_maintenance_allows_admin_and_rate_or_takeover_guard_blocks_provider(monkeypatch):
    from types import SimpleNamespace

    import streamlit as st

    from mentor.hosted.metering import (
        LLMLocalRateLimitError,
        LLMTakenOverError,
        MeteredClient,
        UsageGuard,
    )

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    store.claim_session("student@example.edu", "still-owner", 100, "Chrome", "c" * 16)
    cfg = SimpleNamespace(deploy=SimpleNamespace(mode="hosted", rate_limit_per_minute=1))
    monkeypatch.setattr(st, "session_state", {"_hosted_key_policy": "student", "_hosted_quota": 0})
    import mentor.hosted.authorization as authorization
    monkeypatch.setattr(
        authorization,
        "authorize",
        lambda _cfg, **_kwargs: authorization.Decision(
            "ok" if store.owns_session("student@example.edu", "still-owner") else "taken_over",
            "student@example.edu",
            user("student@example.edu"),
        ),
    )
    guard = UsageGuard(cfg, store, "student@example.edu", "still-owner")
    store.add_usage(
        {
            "email": "student@example.edu",
            "ts": now_text(),
            "provider": "deepseek",
            "model": "m",
            "key_source": "student",
            "input_tokens": 1,
            "output_tokens": 1,
            "estimated": False,
            "ok": True,
            "error_kind": None,
        }
    )
    class Provider:
        calls = 0

        def complete(self, _messages):
            self.calls += 1
            return "should not happen"

    provider = Provider()
    client = MeteredClient(
        provider, guard, store, email="student@example.edu", provider="deepseek", key_source="student"
    )
    with pytest.raises(LLMLocalRateLimitError):
        client.complete([{"role": "user", "content": "prompt"}])
    assert provider.calls == 0
    store.claim_session("student@example.edu", "new-owner", 101, "Firefox", "d" * 16)
    with pytest.raises(LLMTakenOverError):
        client.complete([{"role": "user", "content": "prompt"}])
    assert provider.calls == 0


def test_real_deepseek_stream_usage_is_forwarded_and_metered():
    from types import SimpleNamespace

    from mentor.config import load_config
    from mentor.hosted.metering import MeteredClient
    from mentor.llm.client import LLMClient

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    store.claim_session("student@example.edu", "meter-session", 4, "Chrome", "b" * 16)
    usage = SimpleNamespace(prompt_tokens=12, completion_tokens=5)
    chunks = [
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="answer"))], usage=None),
        SimpleNamespace(choices=[], usage=usage),
    ]
    calls = []
    sdk = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **kwargs: calls.append(kwargs) or iter(chunks))
        )
    )
    provider = LLMClient(load_config(), sdk_client=sdk)

    class Guard:
        def check(self):
            return None

    client = MeteredClient(
        provider, Guard(), store, email="student@example.edu", provider="deepseek", key_source="student"
    )
    assert list(client.stream_chat([{"role": "user", "content": "private prompt"}])) == ["answer"]
    row = store.list_usage(email="student@example.edu")[0]
    assert (row["input_tokens"], row["output_tokens"], row["estimated"]) == (12, 5, False)
    assert calls[0]["stream_options"] == {"include_usage": True}


def test_real_provider_nonstream_usage_and_anthropic_cache_tokens_are_metered():
    from types import SimpleNamespace

    from mentor.config import load_config
    from mentor.hosted.metering import MeteredClient
    from mentor.llm.anthropic_client import AnthropicClient
    from mentor.llm.client import LLMClient

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    store.claim_session("student@example.edu", "meter-session", 4, "Chrome", "b" * 16)

    class Guard:
        def check(self):
            return None

    deepseek_response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="private reply"))],
        usage=SimpleNamespace(prompt_tokens=9, completion_tokens=3),
    )
    ds_sdk = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: deepseek_response))
    )
    ds = MeteredClient(
        LLMClient(load_config(), sdk_client=ds_sdk),
        Guard(),
        store,
        email="student@example.edu",
        provider="deepseek",
        key_source="student",
    )
    assert ds.complete([{"role": "user", "content": "private prompt"}]) == "private reply"

    response = SimpleNamespace(
        stop_reason="end_turn",
        content=[SimpleNamespace(type="text", text="private reply")],
        usage=SimpleNamespace(
            input_tokens=8, output_tokens=2, cache_read_input_tokens=4, cache_creation_input_tokens=1
        ),
    )
    anthropic_sdk = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: response))
    anth = MeteredClient(
        AnthropicClient(load_config(), sdk_client=anthropic_sdk),
        Guard(),
        store,
        email="student@example.edu",
        provider="anthropic",
        key_source="student",
    )
    assert anth.complete([{"role": "user", "content": "private prompt"}]) == "private reply"
    rows = store.list_usage(email="student@example.edu")
    assert [(r["input_tokens"], r["output_tokens"]) for r in rows] == [(9, 3), (13, 2)]
    assert all("private prompt" not in repr(row) and "private reply" not in repr(row) for row in rows)


def test_usage_privacy_scans_all_hosted_account_tables():
    from types import SimpleNamespace

    from mentor.hosted.metering import MeteredClient
    from mentor.hosted.tables import app_settings, audit, sessions, usage, users

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    prompt, reply = "distinctive-prompt-7b", "distinctive-reply-7b"

    class Guard:
        def check(self):
            return None

    class Provider:
        _on_usage = None
        cfg = SimpleNamespace(llm=SimpleNamespace(model="fake"))

        def complete(self, _messages):
            self._on_usage("fake", 2, 1, False)
            return reply

    client = MeteredClient(
        Provider(), Guard(), store, email="student@example.edu", provider="deepseek", key_source="student"
    )
    client.complete([{"role": "user", "content": prompt}])
    with db_engine.connect() as conn:
        for table in (usage, audit, sessions, users, app_settings):
            for row in conn.execute(select(table)).mappings():
                assert prompt not in repr(dict(row))
                assert reply not in repr(dict(row))


def test_hosted_student_key_stays_in_session_and_owner_policy_has_no_input(raw_app, monkeypatch, tmp_path):
    import builtins
    import os
    from pathlib import Path

    import mentor.config as config_module
    from mentor.hosted.tables import app_settings, audit, sessions, usage, users

    db_path = tmp_path / "keys.db"
    db_url = f"sqlite:///{db_path}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    app = _hosted_test_app(raw_app, monkeypatch, db_url, "student@example.edu").run()
    key = "session-only-secret-7b"
    before_env = dict(os.environ)

    def no_write(*_args, **_kwargs):
        raise AssertionError("hosted key attempted a disk write")

    monkeypatch.setattr(config_module, "_replace_env_file", no_write)
    monkeypatch.setattr(Path, "write_text", no_write)
    monkeypatch.setattr(Path, "write_bytes", no_write)
    original_open = builtins.open
    original_path_open = Path.open

    def guarded_open(path, mode="r", *args, **kwargs):
        if any(flag in mode for flag in "wax+"):
            no_write()
        return original_open(path, mode, *args, **kwargs)

    def guarded_path_open(path, mode="r", *args, **kwargs):
        if any(flag in mode for flag in "wax+"):
            no_write()
        return original_path_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(Path, "open", guarded_path_open)
    monkeypatch.setattr(os, "open", no_write)
    app.session_state["hosted_api_key_input"] = key
    app.form_submit_button[-1].click().run()
    assert not app.exception
    assert app.session_state["_session_api_keys"]["deepseek"] == key
    assert dict(os.environ) == before_env
    assert not (tmp_path / ".env").exists()
    with db_engine.connect() as conn:
        for table in (projects, user_state, usage, audit, sessions, users, app_settings):
            for row in conn.execute(select(table)).mappings():
                assert key not in repr(dict(row))

    store.put_user(user("owner@example.edu", key_policy="owner", monthly_token_quota=40))
    owner_app = _hosted_test_app(raw_app, monkeypatch, db_url, "owner@example.edu").run()
    assert not owner_app.exception
    assert not any(item.key == "hosted_api_key_input" for item in owner_app.text_input)
    assert any("40 of 40 tokens left this month" in item.value for item in owner_app.caption)


def test_hosted_maintenance_allows_bootstrap_admin(raw_app, monkeypatch, tmp_path):
    db_url = f"sqlite:///{tmp_path / 'maintenance-admin.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.set_setting("maintenance", '{"on":true,"message":"maintenance"}')
    app = _hosted_test_app(
        raw_app,
        monkeypatch,
        db_url,
        "root@example.edu",
        login_iat=1000,
        admin_emails=["root@example.edu"],
    ).run()
    assert not app.exception
    assert store.get_user("root@example.edu")["role"] == "admin"
    assert not any("maintenance" in item.value for item in app.text)


def test_owner_sidebar_shows_unavailable_when_usage_store_fails(raw_app, monkeypatch, tmp_path):
    from mentor.storage.backend import StoreError

    db_url = f"sqlite:///{tmp_path / 'owner-sidebar-error.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    AccountStore(db_engine).put_user(
        user("owner@example.edu", key_policy="owner", monthly_token_quota=40)
    )
    monkeypatch.setattr(
        admin,
        "month_usage",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(StoreError("unavailable")),
    )
    app = _hosted_test_app(raw_app, monkeypatch, db_url, "owner@example.edu").run()
    assert not app.exception
    assert any("temporarily unavailable" in item.value for item in app.caption)


def test_live_editor_keeps_client_error_parameters_for_status_rendering(monkeypatch):
    from mentor.config import load_config
    from mentor.hosted.metering import LLMAccessError
    from mentor.models import Project
    from mentor.ui.live_editor import _status
    from mentor.writing.live import LiveSession, handle_live_event

    cfg = load_config()
    state = LiveSession(text="A sentence.")
    handle_live_event(
        {"seq": 1, "type": "check", "text": "A sentence."},
        state,
        client_factory=lambda: (_ for _ in ()).throw(
            LLMAccessError("hosted.expired", {"date": "2026-11-01"})
        ),
        cfg=cfg,
        scope="deepseek:test",
        project=Project.new("Paper"),
        chat_pending=False,
    )
    assert state.error_key == "hosted.expired"
    assert state.error_params == {"date": "2026-11-01"}
    session_state = {
        "live_error": state.error_key,
        "live_error_params": state.error_params,
        "llm_provider": "deepseek",
    }
    assert "2026-11-01" in _status([], "A sentence.", cfg, session_state)


def test_identity_switch_clears_previous_account_session_state(raw_app, monkeypatch, tmp_path):
    from types import SimpleNamespace

    import mentor.hosted.gate as gate

    db_url = f"sqlite:///{tmp_path / 'switch.db'}"
    db_engine = create_engine(db_url)
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("first@example.edu"))
    store.put_user(user("second@example.edu"))
    current = {"email": "first@example.edu", "iat": 10, "session": "first-session"}
    monkeypatch.setattr(
        gate,
        "current_identity",
        lambda: SimpleNamespace(email=current["email"], name="Test User", login_iat=current["iat"]),
    )
    monkeypatch.setattr(gate, "current_session_id", lambda: current["session"])
    monkeypatch.setattr(gate, "user_agent_info", lambda: ("Chrome · Linux", "e" * 16))
    from pathlib import Path

    app = raw_app.from_file(Path(__file__).resolve().parents[1] / "app.py")
    app.secrets = {
        "deploy": {"mode": "hosted"},
        "database": {"url": db_url},
        "admin": {"emails": []},
        "auth": {"redirect_uri": "https://example.test"},
    }
    app.run()
    app.session_state.project.name = "First account private project"
    app.session_state["_session_api_keys"] = {"deepseek": "old account secret"}
    current.update(email="second@example.edu", iat=11, session="second-session")
    app.run()
    assert not app.exception
    assert app.session_state["_hosted_email"] == "second@example.edu"
    assert "_session_api_keys" not in app.session_state
    assert app.session_state.project.name != "First account private project"
    assert scalar(
        db_engine,
        select(projects.c.owner_email).where(projects.c.owner_email == "second@example.edu"),
    ) == "second@example.edu"


def test_kicked_fragment_does_not_run_body_or_flush_old_project(monkeypatch):
    from dataclasses import replace
    from datetime import UTC, datetime

    import streamlit as st

    import mentor.hosted.authorization as authorization
    import mentor.ui.persistence as persistence
    from mentor.config import load_config
    from mentor.models import Project
    from mentor.storage.fenced import FencedStore
    from mentor.storage.sql_store import SqlStore

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    store.claim_session("student@example.edu", "new-session", 101, "Chrome", "f" * 16)
    raw_store = SqlStore(db_engine, load_config().storage)
    winner = Project.new("Distinctive winner project")
    current_writer = FencedStore(raw_store, "student@example.edu", "new-session")
    current_writer.save_project("student@example.edu", winner, "")
    winner_attempt = {
        "attempt_id": "d" * 32,
        "ts": datetime.now(UTC).isoformat(),
        "mode": "drill",
        "item_id": "legacy-item",
        "skill": "contractions",
        "score": 80,
        "passed": True,
        "issue_kinds": [],
        "seconds": 1.0,
    }
    current_writer.add_attempt("student@example.edu", winner_attempt)
    raw_store.save_state("student@example.edu", "gym_weak", {"winner": True})
    monkeypatch.setattr(authorization, "_account_store", lambda _cfg: store)
    monkeypatch.setattr(authorization, "secret_section", lambda _name: {})
    cfg = replace(
        load_config(),
        deploy=replace(load_config().deploy, mode="hosted", access_recheck_seconds=0),
        storage=replace(load_config().storage, backend="sql"),
    )
    stale = FencedStore(raw_store, "student@example.edu", "old-session")
    state = {
        "_app_config": cfg,
        "_project_store": stale,
        "_hosted_raw_store": raw_store,
        "_hosted_email": "student@example.edu",
        "_hosted_candidate_email": "student@example.edu",
        "_hosted_candidate_iat": 100,
        "_hosted_session_id": "old-session",
        "_hosted_device_info": ("Firefox · Linux", "e" * 16),
        "_hosted_key_policy": "student",
        "_storage_owner": "student@example.edu",
        "project": Project.from_dict(winner.to_dict()),
        "gym_attempts": [{**winner_attempt, "attempt_id": "e" * 32}],
        "_saved_attempt_ids": {"d" * 32},
        "gym_weak": {"stale": True},
        "_saved_weak_fingerprint": "stale-fingerprint",
    }
    monkeypatch.setattr(st, "session_state", state)
    state["project"].name = "Distinctive stale overwrite"
    invoked = []
    assert persistence.run_persisted_fragment(lambda: invoked.append(True)) is None
    assert not invoked
    assert state["_session_taken_over"] is True
    assert store.get_session("student@example.edu")["session_id"] == "new-session"
    assert raw_store.load_project("student@example.edu", winner.id)[0].name == "Distinctive winner project"
    assert [row["attempt_id"] for row in raw_store.attempts("student@example.edu")] == ["d" * 32]
    assert raw_store.load_state("student@example.edu", "gym_weak") == {"winner": True}


def test_metered_client_sums_usage_from_retried_provider_attempts():
    from mentor.hosted.metering import MeteredClient

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)

    class Guard:
        def check(self):
            return None

    class RetryingProvider:
        _on_usage = None
        cfg = type("Cfg", (), {"llm": type("LLM", (), {"model": "retry-model"})()})()

        def complete(self, _messages):
            # Both billed responses in the logical call contribute to its one usage row.
            self._on_usage("retry-model", 4, 1, False)
            self._on_usage("retry-model", 6, 2, False)
            return "reply"

    client = MeteredClient(
        RetryingProvider(),
        Guard(),
        store,
        email="student@example.edu",
        provider="deepseek",
        key_source="student",
    )
    client.complete([{"role": "user", "content": "prompt"}])
    rows = store.list_usage(email="student@example.edu")
    assert len(rows) == 1
    assert (rows[0]["input_tokens"], rows[0]["output_tokens"]) == (10, 3)


def test_real_anthropic_stream_usage_with_cache_tokens_is_metered():
    from types import SimpleNamespace

    from mentor.config import load_config
    from mentor.hosted.metering import MeteredClient
    from mentor.llm.anthropic_client import AnthropicClient

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    store.claim_session("student@example.edu", "anthropic-stream", 9, "Chrome", "a" * 16)
    final = SimpleNamespace(
        stop_reason="end_turn",
        usage=SimpleNamespace(
            input_tokens=10,
            output_tokens=4,
            cache_read_input_tokens=3,
            cache_creation_input_tokens=2,
        ),
    )

    class FakeStream:
        text_stream = ["streamed answer"]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def get_final_message(self):
            return final

    sdk = SimpleNamespace(messages=SimpleNamespace(stream=lambda **_kwargs: FakeStream()))
    client = MeteredClient(
        AnthropicClient(load_config(), sdk_client=sdk),
        type("Guard", (), {"check": lambda _self: None})(),
        store,
        email="student@example.edu",
        provider="anthropic",
        key_source="student",
    )
    assert list(client.stream_chat([{"role": "user", "content": "private"}])) == ["streamed answer"]
    row = store.list_usage(email="student@example.edu")[0]
    assert (row["input_tokens"], row["output_tokens"], row["estimated"]) == (15, 4, False)


def test_hosted_key_revision_rebuilds_cached_provider_client(monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace

    import streamlit as st

    from mentor.config import load_config
    from mentor.hosted.accounts import AccountStore
    from mentor.storage.migrations import migrate
    from mentor.ui.llm_session import get_session_client

    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    store.claim_session("student@example.edu", "key-session", 3, "Chrome", "a" * 16)
    class SessionState(dict):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__

    state = SessionState({
        "_project_store": SimpleNamespace(engine=db_engine),
        "_hosted_email": "student@example.edu",
        "_hosted_candidate_email": "student@example.edu",
        "_hosted_candidate_iat": 3,
        "_hosted_session_id": "key-session",
        "_hosted_key_policy": "student",
        "_session_key_revision": 0,
        "_hosted_cached_row": user("student@example.edu"),
        "_hosted_access_checked_at": 0,
    })
    monkeypatch.setattr(st, "session_state", state)
    base = load_config()
    cfg = replace(
        base,
        deploy=replace(base.deploy, mode="hosted", access_recheck_seconds=0),
        storage=replace(base.storage, backend="sql"),
    )
    made = []

    def factory(*_args):
        client = SimpleNamespace(_on_usage=None)
        made.append(client)
        return client

    first = get_session_client(cfg, factory=factory, revision_getter=lambda: state["_session_key_revision"])
    store.put_user(user("student@example.edu", key_policy="owner"))
    second = get_session_client(cfg, factory=factory, revision_getter=lambda: state["_session_key_revision"])
    assert first is not second
    assert len(made) == 2


def test_hosted_sign_in_card_with_auth_config_does_not_open_storage(raw_app, monkeypatch, tmp_path):
    import mentor.config as config_module
    import mentor.hosted.gate as gate
    import mentor.ui.persistence as persistence

    app = _hosted_test_app(raw_app, monkeypatch, f"sqlite:///{tmp_path / 'signin.db'}", "unused@example.edu")
    monkeypatch.setattr(gate, "current_identity", lambda: None)
    monkeypatch.setattr(
        config_module, "load_env_file", lambda *_args: pytest.fail("hosted app loaded .env")
    )
    monkeypatch.setattr(persistence, "get_stores", lambda _cfg: pytest.fail("signed-out gate opened storage"))
    monkeypatch.setattr(
        persistence,
        "start_session",
        lambda _cfg: pytest.fail("signed-out gate started persistence"),
    )
    monkeypatch.setattr(persistence, "autosave", lambda _cfg: pytest.fail("signed-out gate autosaved"))
    result = app.run()
    assert not result.exception
    assert any(button.label == "Sign in with Google" for button in result.button)
    assert not result.sidebar.button


def test_current_identity_verifies_email_and_fails_closed_for_bad_iat(monkeypatch):
    from types import SimpleNamespace

    import streamlit as st

    from mentor.hosted.identity import current_identity

    monkeypatch.setattr(st, "user", SimpleNamespace(
        is_logged_in=True, email=" Learner@Example.edu ", name="Learner", email_verified=True, iat="42"
    ))
    identity = current_identity()
    assert (identity.email, identity.name, identity.login_iat) == ("learner@example.edu", "Learner", 42)
    monkeypatch.setattr(
        st,
        "user",
        SimpleNamespace(is_logged_in=True, email="a@b.test", email_verified=False, iat=42),
    )
    assert current_identity() is None
    monkeypatch.setattr(st, "user", SimpleNamespace(is_logged_in=True, email="a@b.test", iat=None))
    assert current_identity().login_iat == 0
    monkeypatch.setattr(st, "user", SimpleNamespace(is_logged_in=True, email="a@b.test", iat="not-an-int"))
    assert current_identity().login_iat == 0


def test_atomic_claim_rejects_older_login_after_newer_claim():
    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("student@example.edu"))
    assert store.claim_session("student@example.edu", "newer", 200, "Chrome", "a" * 16)
    assert not store.claim_session("student@example.edu", "older", 199, "Firefox", "b" * 16)
    assert store.get_session("student@example.edu")["session_id"] == "newer"


def test_account_session_listing_wraps_database_failure_safely():
    from types import SimpleNamespace

    def failed_connect():
        raise RuntimeError("database url and password must not leak")

    with pytest.raises(StoreError) as error:
        AccountStore(SimpleNamespace(connect=failed_connect)).list_sessions()
    assert error.value.kind == "unavailable"
    assert "password" not in str(error.value)


def test_authorization_reacquires_store_before_session_check(monkeypatch):
    from types import SimpleNamespace

    import streamlit as st

    import mentor.hosted.authorization as authorization
    import mentor.ui.persistence as persistence
    from mentor.config import load_config
    from mentor.storage.sql_store import SqlStore

    first_engine, recovered_engine = engine(), engine()
    migrate(first_engine)
    migrate(recovered_engine)
    replacement = SqlStore(recovered_engine, load_config().storage)
    monkeypatch.setattr(
        persistence,
        "get_stores",
        lambda _cfg: (replacement, None),
    )
    monkeypatch.setattr(
        st,
        "session_state",
        {"_project_store": SimpleNamespace(engine=first_engine)},
    )
    result = authorization._account_store(SimpleNamespace())
    assert result.engine is recovered_engine
    assert st.session_state["_hosted_raw_store"] is replacement


def test_sql_fence_rejects_stale_create_update_delete_practice_and_state():
    from mentor.config import load_config
    from mentor.models import Project
    from mentor.storage.fenced import FencedStore
    from mentor.storage.sql_store import SqlStore

    db_engine = engine()
    cfg = load_config().storage
    store = SqlStore(db_engine, cfg)
    accounts = AccountStore(db_engine)
    accounts.put_user(user("student@example.edu"))
    assert accounts.claim_session("student@example.edu", "new-session", 200, "Chrome", "a" * 16)
    current = FencedStore(store, "student@example.edu", "new-session")
    old = FencedStore(store, "student@example.edu", "old-session")
    saved = Project.new("Distinctive current project")
    current.save_project("student@example.edu", saved, "")

    stale = Project.from_dict(saved.to_dict())
    stale.name = "stale overwrite"
    with pytest.raises(StoreError) as update_error:
        old.save_project("student@example.edu", stale, "")
    assert update_error.value.kind == "taken_over"
    imported = Project.new("stale import")
    with pytest.raises(StoreError, match="taken_over"):
        old.save_project("student@example.edu", imported, "")
    with pytest.raises(StoreError, match="taken_over"):
        old.delete_project("student@example.edu", saved.id)
    attempt = {
        "attempt_id": "c" * 32,
        "ts": "2026-11-02T00:00:00+00:00",
        "mode": "drill",
        "item_id": "legacy-item",
        "skill": "contractions",
        "score": 80,
        "passed": True,
        "issue_kinds": [],
        "seconds": 2.0,
    }
    with pytest.raises(StoreError, match="taken_over"):
        old.add_attempt("student@example.edu", attempt)
    with pytest.raises(StoreError, match="taken_over"):
        old.save_state("student@example.edu", "gym_weak", {"stale": True})
    assert store.load_project("student@example.edu", saved.id)[0].name == "Distinctive current project"
    assert store.list_projects("student@example.edu")[0].id == saved.id
    assert store.attempts("student@example.edu") == []
    assert store.load_state("student@example.edu", "gym_weak") == {}


def test_real_project_create_and_import_helpers_use_session_fences(monkeypatch):
    import json
    from dataclasses import replace

    import streamlit as st

    import mentor.ui.projects as project_actions
    from mentor.config import load_config
    from mentor.models import Project
    from mentor.storage.fenced import FencedStore
    from mentor.storage.sql_store import SqlStore

    db_engine = engine()
    migrate(db_engine)
    accounts = AccountStore(db_engine)
    accounts.put_user(user("student@example.edu"))
    accounts.claim_session("student@example.edu", "current", 100, "Chrome", "a" * 16)
    base = load_config()
    cfg = replace(base, storage=replace(base.storage, backend="sql"))
    raw = SqlStore(db_engine, cfg.storage)
    fenced = FencedStore(raw, "student@example.edu", "current")
    monkeypatch.setattr(project_actions, "autosave", lambda _cfg: True)
    monkeypatch.setattr(
        st,
        "session_state",
        {"_last_project_size": 0, "_project_max_size": cfg.storage.max_project_bytes},
    )

    created = project_actions._create_project("Created through menu", fenced, "student@example.edu", cfg)
    source = Project.new("Imported through menu")
    imported = project_actions._import_project_data(
        json.dumps(source.to_dict()).encode(), fenced, "student@example.edu", cfg
    )
    assert raw.load_project("student@example.edu", created.id)[0].name == "Created through menu"
    assert raw.load_project("student@example.edu", imported.id)[0].name == "Imported through menu"

    accounts.claim_session("student@example.edu", "newer", 101, "Firefox", "b" * 16)
    with pytest.raises(StoreError) as create_error:
        project_actions._create_project("Stale create", fenced, "student@example.edu", cfg)
    assert create_error.value.kind == "taken_over"
    with pytest.raises(StoreError) as import_error:
        project_actions._import_project_data(
            json.dumps(source.to_dict()).encode(), fenced, "student@example.edu", cfg
        )
    assert import_error.value.kind == "taken_over"


@pytest.mark.parametrize("mutation", ["save", "delete", "create", "import", "practice", "state"])
def test_sqlite_immediate_transaction_serializes_takeover_after_fence(
    monkeypatch, tmp_path, mutation
):
    import threading
    from dataclasses import replace

    from mentor.config import load_config
    from mentor.models import Project
    from mentor.storage.fenced import FencedStore
    from mentor.storage.sql_store import SqlStore, make_engine

    url = f"sqlite:///{tmp_path / f'{mutation}.db'}"
    first_engine, second_engine = make_engine(url), make_engine(url)
    accounts = AccountStore(first_engine)
    accounts.put_user(user("student@example.edu"))
    accounts.claim_session("student@example.edu", "old", 100, "Chrome", "a" * 16)
    cfg = replace(load_config(), storage=replace(load_config().storage, backend="sql"))
    raw = SqlStore(first_engine, cfg.storage)
    old = FencedStore(raw, "student@example.edu", "old")
    project = Project.new("Fence target")
    raw.save_project("student@example.edu", project, "")
    if mutation == "delete":
        def action():
            return old.delete_project("student@example.edu", project.id)
    elif mutation == "save":
        project.name = "Updated before claim commits"
        def action():
            return old.save_project("student@example.edu", project, "")
    elif mutation in {"create", "import"}:
        created = Project.new(f"{mutation.title()} before claim commits")
        def action():
            return old.save_project("student@example.edu", created, "")
    elif mutation == "practice":
        row = {
            "attempt_id": "f" * 32, "ts": now_text(), "mode": "drill", "item_id": "legacy-item",
            "skill": "contractions", "score": 80, "passed": True, "issue_kinds": [], "seconds": 1.0,
        }
        def action():
            return old.add_attempt("student@example.edu", row)
    else:
        def action():
            return old.save_state("student@example.edu", "gym_weak", {"pre_claim": True})

    validation_reached = threading.Event()
    claim_entered = threading.Event()
    claim_done = threading.Event()
    claim_result = []
    original_assert = __import__("mentor.storage.sql_store", fromlist=["_assert_fence"])._assert_fence

    def start_claim_after_valid_fence(connection, fence):
        original_assert(connection, fence)
        if not validation_reached.is_set():
            validation_reached.set()

            def claim():
                claim_entered.set()
                claim_result.append(
                    AccountStore(second_engine).claim_session(
                        "student@example.edu", "new", 101, "Firefox", "b" * 16
                    )
                )
                claim_done.set()

            threading.Thread(target=claim, daemon=True).start()
            assert claim_entered.wait(2)

    import mentor.storage.sql_store as sql_store

    monkeypatch.setattr(sql_store, "_assert_fence", start_claim_after_valid_fence)
    action()
    assert validation_reached.is_set()
    assert claim_done.wait(5)
    assert claim_result == [True]
    assert AccountStore(second_engine).get_session("student@example.edu")["session_id"] == "new"


def test_admin_audit_failure_rolls_back_user_change(monkeypatch):
    db_engine = engine()
    migrate(db_engine)
    store = AccountStore(db_engine)
    store.put_user(user("admin@example.edu", role="admin"))
    store.put_user(user("student@example.edu"))
    monkeypatch.setattr(admin, "_audit", lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError()))
    with pytest.raises(StoreError) as error:
        admin.update_user(store, "admin@example.edu", "student@example.edu", status="suspended")
    assert error.value.kind == "unavailable"
    assert store.get_user("student@example.edu")["status"] == "active"


def test_admin_removal_uses_postgres_user_then_session_lock_order(monkeypatch):
    from types import SimpleNamespace

    from sqlalchemy.dialects import postgresql

    store = AccountStore(engine())

    class Result:
        def __init__(self, mapping=None, scalar=None):
            self.mapping, self.scalar = mapping, scalar

        def mappings(self):
            return self

        def first(self):
            return self.mapping

        def scalar_one_or_none(self):
            return self.scalar

    class RecordingConnection:
        dialect = SimpleNamespace(name="postgresql")

        def __init__(self):
            self.sql = []
            self.user_reads = 0

        def execute(self, statement):
            sql = str(statement.compile(dialect=postgresql.dialect()))
            self.sql.append(sql)
            if sql.startswith("SELECT") and "FROM users" in sql:
                self.user_reads += 1
                if self.user_reads == 1:
                    return Result(mapping={
                        "email": "admin@example.edu", "role": "admin", "status": "active",
                        "expires_at": None,
                    })
                return Result(scalar="student@example.edu")
            return Result()

    connection = RecordingConnection()
    monkeypatch.setattr(
        store, "transaction", lambda operation, **_kwargs: operation(connection)
    )
    admin.remove_user(store, "admin@example.edu", "student@example.edu")
    target_lock = next(
        index for index, sql in enumerate(connection.sql)
        if sql.startswith("SELECT") and "FROM users" in sql and "FOR UPDATE" in sql
    )
    session_delete = next(
        index for index, sql in enumerate(connection.sql) if sql.startswith("DELETE FROM sessions")
    )
    user_delete = next(
        index for index, sql in enumerate(connection.sql) if sql.startswith("DELETE FROM users")
    )
    assert target_lock < session_delete < user_delete


def test_revocation_transaction_serializes_against_a_login_claim(monkeypatch, tmp_path):
    import threading
    from datetime import UTC, datetime

    from mentor.storage.sql_store import make_engine

    url = f"sqlite:///{tmp_path / 'revocation-race.db'}"
    first_engine, second_engine = make_engine(url), make_engine(url)
    accounts = AccountStore(first_engine)
    accounts.put_user(user("admin@example.edu", role="admin"))
    accounts.put_user(user("student@example.edu"))
    old_iat = int(datetime.now(UTC).timestamp()) - 1
    accounts.claim_session("student@example.edu", "old", old_iat, "Chrome", "a" * 16)
    revocation_locked = threading.Event()
    claim_started = threading.Event()
    finish_revocation = threading.Event()
    claim_result = []

    def pause_after_revocation(*_args, **_kwargs):
        revocation_locked.set()
        assert finish_revocation.wait(5)

    monkeypatch.setattr(admin, "_audit", pause_after_revocation)
    signout = threading.Thread(
        target=lambda: admin.sign_out_everywhere(accounts, "admin@example.edu", "student@example.edu"),
        daemon=True,
    )
    signout.start()
    assert revocation_locked.wait(5)

    def claim():
        claim_started.set()
        claim_result.append(
            AccountStore(second_engine).claim_session(
                "student@example.edu", "late", old_iat, "Firefox", "b" * 16
            )
        )

    contender = threading.Thread(target=claim, daemon=True)
    contender.start()
    assert claim_started.wait(2)
    assert not claim_result
    finish_revocation.set()
    signout.join(5)
    contender.join(5)
    assert not signout.is_alive() and not contender.is_alive()
    assert claim_result == [False]
    assert AccountStore(second_engine).get_session("student@example.edu") is None


def test_hosted_key_config_rejects_disk_mutations_and_never_reads_provider_env(monkeypatch, tmp_path):
    import os
    from dataclasses import replace

    import streamlit as st

    import mentor.config as config_module
    from mentor.config import (
        ConfigError,
        forget_api_key,
        get_api_key,
        load_config,
        save_api_key,
        scholar_keys,
    )
    from mentor.hosted import keys

    base = load_config()
    cfg = replace(base, deploy=replace(base.deploy, mode="hosted"), root=tmp_path)
    st.session_state.clear()
    st.session_state.update({
        "_hosted_key_policy": "student",
        "_session_api_keys": {"deepseek": "session-only-key"},
    })
    monkeypatch.setattr(
        keys,
        "secret_section",
        lambda name: {"deepseek": "owner-key"} if name == "llm_keys" else {},
    )

    class EnvProbe(dict):
        def get(self, name, default=None):
            if name in {
                cfg.llm.api_key_env,
                cfg.anthropic.api_key_env,
                cfg.scholar.openalex_key_env,
                cfg.scholar.core_key_env,
                cfg.scholar.semantic_scholar_key_env,
            }:
                raise AssertionError("hosted config read a provider environment variable")
            return super().get(name, default)

    monkeypatch.setattr(config_module.os, "environ", EnvProbe(dict(os.environ)))
    assert get_api_key(cfg, "deepseek") == "session-only-key"
    assert scholar_keys(cfg) == {"openalex": "", "core": "", "semantic_scholar": ""}
    monkeypatch.setattr(config_module, "_replace_env_file", lambda *_args: pytest.fail("attempted key write"))
    with pytest.raises(ConfigError):
        save_api_key(cfg, "deepseek", "blocked-key")
    with pytest.raises(ConfigError):
        forget_api_key(cfg, "deepseek")
    assert not (tmp_path / ".env").exists()


def test_session_touch_writes_only_after_configured_gap(monkeypatch):
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    import streamlit as st

    import mentor.hosted.authorization as authorization
    from mentor.config import load_config

    db_engine = engine()
    migrate(db_engine)
    accounts = AccountStore(db_engine)
    accounts.put_user(user("student@example.edu"))
    accounts.claim_session("student@example.edu", "browser", 10, "Chrome", "a" * 16)
    state = {
        "_hosted_candidate_email": "student@example.edu",
        "_hosted_candidate_iat": 10,
        "_hosted_session_id": "browser",
        "_hosted_device_info": ("Chrome · Linux", "a" * 16),
        "_hosted_key_policy": "student",
        "_session_claimed": True,
    }
    monkeypatch.setattr(st, "session_state", state)
    monkeypatch.setattr(authorization, "_account_store", lambda _cfg: accounts)
    monkeypatch.setattr(authorization, "secret_section", lambda _name: {})
    base = load_config()
    cfg = replace(
        base,
        deploy=replace(base.deploy, mode="hosted", access_recheck_seconds=0, session_touch_seconds=60),
    )
    touches = []
    original = accounts.touch_session
    monkeypatch.setattr(accounts, "touch_session", lambda *args: (touches.append(args), original(*args))[1])
    assert authorization.authorize(cfg).status == "ok"
    assert touches == []
    old = (datetime.now(UTC) - timedelta(seconds=61)).isoformat(timespec="seconds")
    accounts._update(
        __import__("mentor.hosted.tables", fromlist=["sessions"]).sessions,
        __import__("mentor.hosted.tables", fromlist=["sessions"]).sessions.c.email == "student@example.edu",
        {"last_seen": old},
    )
    assert authorization.authorize(cfg).status == "ok"
    assert len(touches) == 1


def test_warmed_authorization_uses_one_joined_select_per_full_run(monkeypatch):
    from dataclasses import replace
    from datetime import UTC, datetime

    import streamlit as st
    from sqlalchemy import event

    import mentor.hosted.authorization as authorization
    from mentor.config import load_config

    db_engine = engine()
    migrate(db_engine)
    accounts = AccountStore(db_engine)
    accounts.put_user(user("student@example.edu"))
    accounts.claim_session("student@example.edu", "browser", 10, "Chrome", "a" * 16)
    monkeypatch.setattr(authorization, "_account_store", lambda _cfg: accounts)
    monkeypatch.setattr(authorization, "secret_section", lambda _name: {})
    state = {
        "_authorization_execution_id": "full-run-1",
        "_hosted_candidate_email": "student@example.edu",
        "_hosted_candidate_iat": 10,
        "_hosted_candidate_name": "Student",
        "_hosted_session_id": "browser",
        "_hosted_device_info": ("Chrome · Linux", "a" * 16),
        "_session_claimed": True,
        "_hosted_cached_row": user("student@example.edu"),
        "_hosted_cached_settings": {"maintenance": {"on": False, "message": ""}},
        "_hosted_access_checked_at": datetime.now(UTC).timestamp(),
        "_hosted_key_policy": "student",
    }
    monkeypatch.setattr(st, "session_state", state)
    base = load_config()
    cfg = replace(
        base,
        deploy=replace(base.deploy, mode="hosted", access_recheck_seconds=30),
        storage=replace(base.storage, backend="sql"),
    )
    selects = []
    event.listen(
        db_engine,
        "before_cursor_execute",
        lambda _conn, _cursor, statement, _params, _context, _many: (
            selects.append(statement) if statement.lstrip().upper().startswith("SELECT") else None
        ),
    )
    assert authorization.authorize(cfg).status == "ok"
    # Gate, startup, and both autosaves share this one warmed full-run query.
    assert len(selects) == 1
    assert "LEFT OUTER JOIN sessions" in selects[0]
    assert authorization.authorize(cfg).status == "ok"
    assert len(selects) == 1


def test_hosted_block_card_hides_streamlit_top_and_sidebar_navigation(monkeypatch):
    import streamlit as st

    from mentor.ui.theme import inject_css

    captured = []
    monkeypatch.setattr(st, "markdown", lambda value, **_kwargs: captured.append(value))
    inject_css()
    css = "\n".join(captured)
    assert '.stApp:has(.st-key-hosted-card) [data-testid="stTopNav"]' in css
    assert '.stApp:has(.st-key-hosted-card) [data-testid="stTopNavPopoverBody"]' in css
    assert '.stApp:has(.st-key-hosted-card) [data-testid="stSidebarNav"]' in css


def test_usage_guard_month_source_and_rolling_minute_boundaries(monkeypatch):
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    import streamlit as st

    import mentor.hosted.metering as metering
    from mentor.config import load_config
    from mentor.hosted.metering import LLMLocalRateLimitError, LLMQuotaError, UsageGuard
    from mentor.hosted.tables import usage

    db_engine = engine()
    migrate(db_engine)
    accounts = AccountStore(db_engine)
    now = datetime.now(UTC)

    def record(ts, source, inp, out):
        accounts.add_usage({
            "email": "student@example.edu", "ts": ts.isoformat(), "provider": "deepseek",
            "model": "test", "key_source": source, "input_tokens": inp, "output_tokens": out,
            "estimated": False, "ok": True, "error_kind": None,
        })

    prior_month = (now.replace(day=1) - timedelta(days=1)).replace(day=15)
    record(now - timedelta(seconds=61), "student", 500, 0)
    record(prior_month, "owner", 500, 0)
    record(now - timedelta(seconds=20), "student", 500, 0)
    record(now - timedelta(seconds=19), "owner", 6, 2)
    state = {"_hosted_key_policy": "owner", "_hosted_quota": 10}
    monkeypatch.setattr(st, "session_state", state)
    cfg = load_config()
    cfg = replace(cfg, deploy=replace(cfg.deploy, mode="hosted", rate_limit_per_minute=20))
    guard = UsageGuard(cfg, accounts, "student@example.edu", "browser")
    guard._check()  # Old, previous-month, and student-key tokens do not count toward the owner quota.
    record(now - timedelta(seconds=18), "owner", 2, 0)
    with pytest.raises(LLMQuotaError):
        guard._check()

    # Any key source counts for the minute rate, including the exact rolling window.
    accounts._delete(usage, usage.c.email == "student@example.edu")
    state["_hosted_key_policy"] = "student"

    class FixedClock:
        @staticmethod
        def now(_tz=None):
            return now

    monkeypatch.setattr(metering, "datetime", FixedClock)
    guard.cfg = replace(cfg, deploy=replace(cfg.deploy, rate_limit_per_minute=1))
    record(now - timedelta(seconds=61), "student", 1, 0)
    guard._check()
    record(now - timedelta(seconds=60), "owner", 1, 0)
    with pytest.raises(LLMLocalRateLimitError):
        guard._check()


def test_metered_recorder_failure_does_not_break_provider_result():
    from mentor.hosted.metering import MeteredClient

    class Guard:
        def check(self):
            return None

    class Provider:
        _on_usage = None

        def complete(self, _messages):
            self._on_usage("model", 4, 2, False)
            return "answer"

    class BrokenRecorder:
        def add_usage(self, _row):
            raise StoreError("unavailable")

    client = MeteredClient(
        Provider(), Guard(), BrokenRecorder(), email="student@example.edu", provider="deepseek",
        key_source="student",
    )
    assert client.complete([{"role": "user", "content": "prompt"}]) == "answer"


def test_real_provider_stream_retries_and_interruption_keep_attempt_usage():
    from dataclasses import replace
    from types import SimpleNamespace

    import anthropic
    import httpx2
    import openai

    from mentor.config import load_config
    from mentor.hosted.metering import MeteredClient
    from mentor.llm.anthropic_client import AnthropicClient
    from mentor.llm.client import LLMClient

    db_engine = engine()
    migrate(db_engine)
    accounts = AccountStore(db_engine)
    base = load_config()
    cfg = replace(
        base,
        llm=replace(base.llm, max_retries=1),
        anthropic=replace(base.anthropic, max_retries=1),
    )

    class Guard:
        def check(self):
            return None

    first_ds = SimpleNamespace(choices=[], usage=SimpleNamespace(prompt_tokens=20, completion_tokens=0))
    second_ds = [
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="answer"))], usage=None),
        SimpleNamespace(choices=[], usage=SimpleNamespace(prompt_tokens=7, completion_tokens=3)),
    ]
    ds_calls = []

    def ds_create(**kwargs):
        ds_calls.append(kwargs)
        if len(ds_calls) == 1:
            def failed_stream():
                yield first_ds
                raise openai.APITimeoutError(httpx2.Request("POST", "https://api.example.test"))
            return failed_stream()
        return iter(second_ds)

    ds_sdk = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=ds_create)))
    ds = MeteredClient(
        LLMClient(cfg, sdk_client=ds_sdk, sleep=lambda _seconds: None), Guard(), accounts,
        email="student@example.edu", provider="deepseek", key_source="student",
    )
    assert list(ds.stream_chat([{"role": "user", "content": "retry prompt"}])) == ["answer"]
    ds_row = accounts.list_usage(email="student@example.edu")[0]
    assert (ds_row["input_tokens"], ds_row["output_tokens"], ds_row["ok"]) == (27, 3, True)
    assert ds_calls[0]["stream_options"] == {"include_usage": True}

    start_usage = SimpleNamespace(input_tokens=9, cache_read_input_tokens=1, cache_creation_input_tokens=2)
    delta_usage = SimpleNamespace(output_tokens=0)
    success_usage = SimpleNamespace(input_tokens=5, output_tokens=4,
                                     cache_read_input_tokens=0, cache_creation_input_tokens=0)

    class EventStream:
        def __init__(self, events, final=None):
            self.events, self.final = events, final

        def __iter__(self):
            yield from self.events

        def get_final_message(self):
            if isinstance(self.final, Exception):
                raise self.final
            return self.final

    class StreamManager:
        def __init__(self, stream):
            self.stream = stream

        def __enter__(self):
            return self.stream

        def __exit__(self, *_args):
            return None

    anth_calls = []

    def anth_stream(**_kwargs):
        anth_calls.append(True)
        if len(anth_calls) == 1:
            events = [
                SimpleNamespace(type="message_start", message=SimpleNamespace(usage=start_usage)),
                SimpleNamespace(type="message_delta", usage=delta_usage),
            ]
            error = anthropic.APITimeoutError(httpx2.Request("POST", "https://api.example.test"))
            return StreamManager(EventStream(events, error))
        final = SimpleNamespace(stop_reason="end_turn", usage=success_usage)
        events = [
            SimpleNamespace(type="message_start", message=SimpleNamespace(usage=success_usage)),
            SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="text_delta", text="ok")),
            SimpleNamespace(type="message_delta", usage=success_usage),
        ]
        return StreamManager(EventStream(events, final))

    anth_sdk = SimpleNamespace(messages=SimpleNamespace(stream=anth_stream))
    anth = MeteredClient(
        AnthropicClient(cfg, sdk_client=anth_sdk, sleep=lambda _seconds: None), Guard(), accounts,
        email="student@example.edu", provider="anthropic", key_source="student",
    )
    assert list(anth.stream_chat([{"role": "user", "content": "retry prompt"}])) == ["ok"]
    anth_row = accounts.list_usage(email="student@example.edu")[1]
    assert (anth_row["input_tokens"], anth_row["output_tokens"], anth_row["ok"]) == (17, 4, True)

    # Closing a live stream still records the usage gathered before the close.
    ds_partial_stream = iter([
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="half"))], usage=None)
    ])
    ds_partial = MeteredClient(
        LLMClient(
            cfg,
            sdk_client=SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(
                    create=lambda **_kwargs: ds_partial_stream
                ))
            ),
            sleep=lambda _seconds: None,
        ),
        Guard(), accounts, email="student@example.edu", provider="deepseek", key_source="student",
    )
    ds_iterator = ds_partial.stream_chat([{"role": "user", "content": "interrupt prompt"}])
    assert next(ds_iterator) == "half"
    ds_iterator.close()
    ds_partial_row = accounts.list_usage(email="student@example.edu")[2]
    assert ds_partial_row["estimated"] is True
    assert (ds_partial_row["input_tokens"], ds_partial_row["output_tokens"]) == (4, 1)

    class PartialStream:
        def __init__(self, events):
            self.events = iter(events)

        def __iter__(self):
            return self

        def __next__(self):
            return next(self.events)

        def get_final_message(self):
            raise AssertionError("closed stream has no final message")

    partial_delta = SimpleNamespace(type="text_delta", text="half")
    partial_event = SimpleNamespace(type="content_block_delta", delta=partial_delta)
    partial_stream = PartialStream([
        SimpleNamespace(type="message_start", message=SimpleNamespace(usage=start_usage)), partial_event,
    ])
    partial_client = MeteredClient(
        AnthropicClient(cfg, sdk_client=SimpleNamespace(
            messages=SimpleNamespace(stream=lambda **_kwargs: StreamManager(partial_stream))
        )),
        Guard(), accounts, email="student@example.edu", provider="anthropic", key_source="student",
    )
    long_prompt = "long observed prompt " * 100
    iterator = partial_client.stream_chat([{"role": "user", "content": long_prompt}])
    assert next(iterator) == "half"
    iterator.close()
    partial_row = accounts.list_usage(email="student@example.edu")[3]
    assert partial_row["estimated"] is True
    # Even a much larger fallback estimate must not replace observed input usage.
    assert (partial_row["input_tokens"], partial_row["output_tokens"]) == (12, 1)


def test_chat_reuses_client_but_stale_owner_policy_blocks_second_dispatch(monkeypatch):
    from contextlib import nullcontext
    from dataclasses import replace

    import streamlit as st

    import mentor.hosted.authorization as authorization
    import mentor.ui.chat as chat
    from mentor.config import load_config
    from mentor.hosted.metering import MeteredClient, UsageGuard
    from mentor.models import Project

    class SessionState(dict):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__

    state = SessionState({
        "_hosted_key_policy": "owner", "_hosted_quota": 1000, "_session_key_revision": 0,
        "chat_pending": {
            "text": "student prompt", "started": False, "registered": False,
            "stream": None, "model_text": None, "isolated": False,
        },
        "chat_attachment": None,
    })
    monkeypatch.setattr(st, "session_state", state)
    db_engine = engine()
    migrate(db_engine)
    accounts = AccountStore(db_engine)
    calls = {"complete": 0, "stream": 0}

    class Provider:
        _on_usage = None

        def complete(self, _messages, **_kwargs):
            calls["complete"] += 1
            state["_hosted_key_policy"] = "student"
            state["_session_key_revision"] = 1
            return "Saved project memory."

        def stream_chat(self, _messages):
            calls["stream"] += 1
            yield "should not be sent"

    def authorized(_cfg, **_kwargs):
        policy = state["_hosted_key_policy"]
        return authorization.Decision("ok", "student@example.edu", user(
            "student@example.edu", key_policy=policy
        ))

    monkeypatch.setattr(authorization, "authorize", authorized)
    base = load_config()
    cfg = replace(base, deploy=replace(base.deploy, mode="hosted"))
    client = MeteredClient(
        Provider(), UsageGuard(cfg, accounts, "student@example.edu", "browser"), accounts,
        email="student@example.edu", provider="deepseek", key_source="owner", key_revision=0,
    )
    monkeypatch.setattr(chat, "_get_client", lambda _cfg: client)
    monkeypatch.setattr(chat, "needs_reset", lambda _project, _cfg: True)
    monkeypatch.setattr(chat, "_render_message", lambda *_args: None)
    monkeypatch.setattr(chat.st, "container", lambda **_kwargs: nullcontext())
    monkeypatch.setattr(chat.st, "write_stream", lambda stream: "".join(stream))

    class RerunRequested(Exception):
        pass

    monkeypatch.setattr(chat.st, "rerun", lambda: (_ for _ in ()).throw(RerunRequested()))
    with pytest.raises(RerunRequested):
        chat._run_pending(Project.new("Paper"), cfg, "System", nullcontext())
    assert calls == {"complete": 1, "stream": 0}
    assert state.chat_error["key"] == "hosted.client_unavailable"
