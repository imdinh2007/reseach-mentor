import json
import re
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, insert, select
from sqlalchemy.pool import StaticPool
from streamlit.testing.v1 import AppTest

from mentor.config import load_config
from mentor.hosted import admin
from mentor.hosted.accounts import AccountStore, now_text
from mentor.hosted.authorization import Decision
from mentor.hosted.tables import app_settings, audit, sessions, usage
from mentor.i18n import STRINGS, t
from mentor.models import Message, Project
from mentor.storage.backend import StoreError
from mentor.storage.migrations import migrate
from mentor.storage.sql_store import configure_sqlite_engine, practice_attempts, projects
from mentor.ui import admin as admin_ui


def test_admin_page_stops_before_reading_data_on_denial(monkeypatch, tmp_path):
    monkeypatch.setattr(admin_ui, "authorize", lambda _cfg: Decision("ok", "student@example.edu"))
    monkeypatch.setattr(admin_ui, "_account_store", lambda _cfg: object())
    monkeypatch.setattr(
        admin, "require_admin", lambda *_args, **_kwargs: (_ for _ in ()).throw(admin.PermissionDenied())
    )
    reads = []
    monkeypatch.setattr(admin, "list_users", lambda *_args, **_kwargs: reads.append("users"))

    path = tmp_path / "admin-page-denial-test.py"
    path.write_text(
        "from mentor.ui.admin import render_admin_page\n"
        "from mentor.config import DeployConfig, load_config\n"
        "from dataclasses import replace\n"
        "render_admin_page(replace(load_config(), deploy=DeployConfig(mode='hosted')))\n",
        encoding="utf-8",
    )
    app = AppTest.from_file(str(path))
    app.session_state["_hosted_email"] = "student@example.edu"
    app.session_state["ui_language"] = "en"
    app.run()
    assert any("Admins only" in element.value for element in app.error)
    assert reads == []


def test_admin_page_renders_users_tab_for_authorized_admin(monkeypatch, tmp_path):
    engine = configure_sqlite_engine(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    migrate(engine)
    store = AccountStore(engine)
    now = now_text()
    store.put_user(
        {
            "email": "teacher@example.edu",
            "name": "Teacher",
            "role": "admin",
            "status": "active",
            "expires_at": None,
            "key_policy": "student",
            "monthly_token_quota": 200000,
            "sessions_revoked_before": 0,
            "created_at": now,
            "updated_at": now,
        }
    )
    monkeypatch.setattr(admin_ui, "authorize", lambda _cfg: Decision("ok", "teacher@example.edu"))
    monkeypatch.setattr(admin_ui, "_account_store", lambda _cfg: store)
    monkeypatch.setattr(admin_ui, "_bootstrap", lambda: ["teacher@example.edu"])
    path = tmp_path / "admin-page-test.py"
    path.write_text(
        "from mentor.ui.admin import render_admin_page\n"
        "from mentor.config import DeployConfig, load_config\n"
        "from dataclasses import replace\n"
        "render_admin_page(replace(load_config(), deploy=DeployConfig(mode='hosted')))\n",
        encoding="utf-8",
    )
    app = AppTest.from_file(str(path))
    app.session_state["_hosted_email"] = "teacher@example.edu"
    app.session_state["ui_language"] = "en"
    app.run()
    assert not app.exception
    assert any("Admin" == heading.value for heading in app.title)
    assert any("teacher@example.edu" in frame.value.to_string() for frame in app.dataframe)


def make_store():
    engine = configure_sqlite_engine(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    migrate(engine)
    return engine, AccountStore(engine)


def add_user(store, email, *, role="student", status="active", name="Learner", expiry=None):
    now = now_text()
    store.put_user({
        "email": email, "name": name, "role": role, "status": status, "expires_at": expiry,
        "key_policy": "student", "monthly_token_quota": 200000, "sessions_revoked_before": 0,
        "created_at": now, "updated_at": now,
    })


def page_app(
    monkeypatch,
    tmp_path,
    store,
    *,
    actor="admin@example.edu",
    language="en",
    bootstrap=(),
    patch_access=True,
    secrets=None,
    initial_tab=None,
):
    if patch_access:
        monkeypatch.setattr(
            admin_ui, "authorize", lambda _cfg, **_kwargs: Decision("ok", actor)
        )
        monkeypatch.setattr(admin_ui, "_account_store", lambda _cfg: store)
        monkeypatch.setattr(admin_ui, "_bootstrap", lambda: list(bootstrap))
        monkeypatch.setattr(admin_ui, "secret_section", lambda section: (secrets or {}).get(section, {}))
    path = tmp_path / "admin-app-test.py"
    path.write_text(
        "from mentor.ui.admin import render_admin_page\n"
        "from mentor.config import DeployConfig, load_config\n"
        "from dataclasses import replace\n"
        "render_admin_page(replace(load_config(), deploy=DeployConfig(mode='hosted')))\n",
        encoding="utf-8",
    )
    app = AppTest.from_file(str(path))
    app.session_state["_hosted_email"] = actor
    app.session_state["ui_language"] = language
    if initial_tab:
        app.session_state["adm-tab"] = STRINGS[language][f"admin.tab.{initial_tab}"]
    app.run()
    return app


def select_tab(app, key, language="en"):
    app.session_state["adm-tab"] = STRINGS[language][f"admin.tab.{key}"]
    app.run()
    assert not app.exception


def audit_actions(engine):
    with engine.connect() as conn:
        return [row.action for row in conn.execute(select(audit)).all()]


def test_users_tab_workflow_and_bootstrap_protection(monkeypatch, tmp_path):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin", name="Teacher")
    add_user(store, "one@example.edu", name="One", expiry="2026-12-01")
    add_user(store, "two@example.edu", name="Two")
    app = page_app(monkeypatch, tmp_path, store, bootstrap=["admin@example.edu"])
    assert not app.exception
    assert app.selectbox(key="adm-edit-role").disabled
    assert app.selectbox(key="adm-edit-status").disabled
    assert app.date_input(key="adm-edit-end").disabled

    app.text_area(key="adm-add-text").set_value("new@example.edu one@example.edu invalid")
    next(button for button in app.button if button.label == t("admin.add")).click().run()
    assert store.get_user("new@example.edu") is not None
    listed = admin.list_users(store, "admin@example.edu", ["admin@example.edu"])
    assert [entry["email"] for entry in listed] == [
        "admin@example.edu", "new@example.edu", "one@example.edu", "two@example.edu"
    ]
    audit_rows = admin.list_audit(
        store, "admin@example.edu", bootstrap_emails=["admin@example.edu"]
    )
    add_row = next(row for row in audit_rows if row["action"] == "add_users")
    assert json.loads(add_row["detail"]) == {"count": 1}
    assert any("one@example.edu" in code.value and "invalid" in code.value for code in app.code)

    app.selectbox(key="adm-edit-email").select("one@example.edu").run()
    assert app.text_input(key="adm-edit-name").value == "One"
    app.number_input(key="adm-edit-quota").set_value(240000)
    app.selectbox(key="adm-edit-policy").select("owner")
    app.date_input(key="adm-edit-end").set_value(date(2027, 1, 15))
    next(button for button in app.button if button.label == t("admin.save")).click().run()
    edited = store.get_user("one@example.edu")
    assert (edited["monthly_token_quota"], edited["key_policy"], edited["expires_at"]) == (
        240000, "owner", "2027-01-15"
    )
    app.checkbox(key="adm-edit-noend").check()
    assert not app.date_input(key="adm-edit-end").disabled
    next(button for button in app.button if button.label == t("admin.save")).click().run()
    assert store.get_user("one@example.edu")["expires_at"] is None
    app.checkbox(key="adm-edit-noend").uncheck()
    app.date_input(key="adm-edit-end").set_value(date(2027, 2, 1))
    next(button for button in app.button if button.label == t("admin.save")).click().run()
    assert store.get_user("one@example.edu")["expires_at"] == "2027-02-01"

    app.selectbox(key="adm-edit-email").select("two@example.edu").run()
    assert app.text_input(key="adm-edit-name").value == "Two"
    app.checkbox(key="adm-edit-noend").check()
    next(button for button in app.button if button.label == t("admin.save")).click().run()
    assert store.get_user("two@example.edu")["expires_at"] is None

    app.selectbox(key="adm-edit-email").select("one@example.edu").run()
    app.selectbox(key="adm-edit-status").select("suspended")
    next(button for button in app.button if button.label == t("admin.save")).click().run()
    assert store.get_user("one@example.edu")["status"] == "suspended"

    app.selectbox(key="adm-remove-user").select("two@example.edu").run()
    app.checkbox(key="adm-remove-confirm").check().run()
    app.button(key="adm-remove-button").click().run()
    assert store.get_user("two@example.edu") is None
    app.selectbox(key="adm-remove-user").select("one@example.edu").run()
    app.button(key="adm-user-signout").click().run()
    assert store.get_user("one@example.edu")["sessions_revoked_before"] > 0
    actions = audit_actions(engine)
    assert actions.count("update_user") == 5
    assert actions.count("remove_user") == 1
    assert actions.count("sign_out_everywhere") == 1


@pytest.mark.parametrize(("mode", "role", "expected"), [
    ("hosted", "admin", True), ("hosted", "student", False), ("local", "admin", False),
])
def test_navigation_registers_admin_page_only_for_hosted_admin(monkeypatch, tmp_path, mode, role, expected):
    import streamlit as st

    import mentor.hosted.gate as gate
    import mentor.ui.persistence as persistence
    import mentor.ui.sidebar as sidebar

    titles = []
    monkeypatch.setattr(gate, "hosted_gate", lambda _cfg: st.session_state.update(
        _hosted_role=role, _hosted_email="person@example.edu"
    ))
    monkeypatch.setattr(
        persistence,
        "start_session",
        lambda _cfg: st.session_state.update(project=Project.new("Mine")),
    )
    monkeypatch.setattr(persistence, "autosave", lambda _cfg: True)
    monkeypatch.setattr(sidebar, "render_sidebar", lambda *_args, **_kwargs: None)

    def navigation(pages, **_kwargs):
        titles.extend(page.title for page in pages)
        return SimpleNamespace(title=pages[0].title, run=lambda: None)

    monkeypatch.setattr(st, "navigation", navigation)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py")
    if mode == "hosted":
        app.secrets = {"deploy": {"mode": "hosted"}}
    app.run()
    assert not app.exception
    assert ("Admin" in titles) is expected


def test_hosted_student_cannot_switch_to_unregistered_admin_page(monkeypatch, tmp_path):
    from test_hosted_core import _hosted_test_app, user

    db_url = f"sqlite:///{tmp_path / 'student-nav.db'}"
    engine = create_engine(db_url)
    migrate(engine)
    AccountStore(engine).put_user(user("student@example.edu"))
    app = _hosted_test_app(AppTest, monkeypatch, db_url, "student@example.edu").run()
    with pytest.raises(ValueError, match="Known pages"):
        app.switch_page("mentor/pages/admin.py")


@pytest.mark.parametrize(("email", "role", "status", "decision"), [
    ("student@example.edu", "student", "active", "ok"),
    ("suspended@example.edu", "admin", "suspended", "ok"),
    ("", "", "", "signed_out"),
])
def test_direct_admin_page_denials_do_no_dashboard_reads(
    monkeypatch, tmp_path, email, role, status, decision
):
    engine, store = make_store()
    if email:
        add_user(store, email, role=role, status=status)
    monkeypatch.setattr(admin_ui, "authorize", lambda _cfg: Decision(decision, email))
    store_calls = []
    monkeypatch.setattr(admin_ui, "_account_store", lambda _cfg: store_calls.append("store") or store)
    monkeypatch.setattr(admin_ui, "_bootstrap", lambda: [])
    reads = []
    for name in ("list_users", "list_sessions", "get_settings", "list_audit", "list_project_meta",
                 "practice_overview", "usage_report"):
        monkeypatch.setattr(admin, name, lambda *_args, _name=name, **_kwargs: reads.append(_name))
    app = page_app(monkeypatch, tmp_path, store, actor=email or "", patch_access=False)
    assert any("Admins only" in err.value for err in app.error)
    assert reads == []
    if not email:
        assert "store" not in store_calls
    else:
        assert "store" in store_calls


def test_admin_page_localizes_database_failure_after_role_check(monkeypatch, tmp_path):
    _, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    monkeypatch.setattr(
        admin, "list_users", lambda *_args, **_kwargs: (_ for _ in ()).throw(StoreError("unavailable"))
    )
    app = page_app(monkeypatch, tmp_path, store)
    assert not app.exception
    assert any(t("admin.db_unavailable") in item.value for item in app.error)


@pytest.mark.parametrize("stale_status", ["signed_out", "taken_over"])
def test_stale_admin_callbacks_do_not_mutate_database(monkeypatch, tmp_path, stale_status):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu")
    decisions = []

    def authorize(_cfg, *, fresh=False):
        decisions.append(fresh)
        status = "ok" if not fresh else stale_status
        return Decision(status, "admin@example.edu")

    monkeypatch.setattr(admin_ui, "authorize", authorize)
    monkeypatch.setattr(admin_ui, "_account_store", lambda _cfg: store)
    monkeypatch.setattr(admin_ui, "_bootstrap", lambda: [])
    monkeypatch.setattr(admin_ui, "secret_section", lambda _section: {})
    path = tmp_path / "stale-admin-callback.py"
    path.write_text(
        "import streamlit as st\n"
        "from mentor.ui.admin import _add_users_callback, _callback\n"
        "st.button('add', on_click=_add_users_callback)\n"
        "st.button('remove', on_click=_callback, args=('remove_user', ('student@example.edu',)))\n"
        "if st.session_state.get('adm-message'): st.error(st.session_state['adm-message'][1])\n",
        encoding="utf-8",
    )
    app = AppTest.from_file(str(path))
    app.session_state["adm-store"] = store
    app.session_state["_hosted_email"] = "admin@example.edu"
    app.session_state["adm-cfg"] = replace(
        load_config(), deploy=replace(load_config().deploy, mode="hosted")
    )
    app.session_state["adm-add-text"] = "late@example.edu"
    app.run()
    before = [row["email"] for row in admin.list_users(store, "admin@example.edu")]
    before_audit = audit_actions(engine)
    if stale_status == "signed_out":
        app.button[0].click().run()
    else:
        app.button[1].click().run()
    after = [row["email"] for row in admin.list_users(store, "admin@example.edu")]
    assert after == before
    assert audit_actions(engine) == before_audit
    assert store.get_user("student@example.edu") is not None
    assert decisions[-1] is True
    assert any(t("admin.not_allowed") in item.value for item in app.error)


def test_new_admin_services_reject_student_and_unknown_actors():
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu")
    calls = (
        lambda actor: admin.usage_report(store, actor, since=date(2026, 11, 1), until=date(2026, 11, 2)),
        lambda actor: admin.list_project_meta(store, actor),
        lambda actor: admin.view_project(store, actor, "student@example.edu", "a" * 32),
        lambda actor: admin.practice_overview(store, actor, today=date(2026, 11, 2)),
        lambda actor: admin.practice_detail(store, actor, "student@example.edu", today=date(2026, 11, 2)),
        lambda actor: admin.month_usage_totals(store, actor),
    )
    for actor in ("student@example.edu", "missing@example.edu"):
        for call in calls:
            with pytest.raises(admin.PermissionDenied):
                call(actor)


def test_sessions_tab_hides_identifiers_and_signs_user_out(monkeypatch, tmp_path):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu", name="Student")
    now = now_text()
    with engine.begin() as conn:
        conn.execute(insert(sessions).values(
            email="student@example.edu", session_id="private-session-id", login_iat=1,
            device_label="Chrome · Linux", ua_hash="private-agent-hash", started_at=now, last_seen=now,
        ))
    app = page_app(monkeypatch, tmp_path, store)
    select_tab(app, "sessions")
    rendered = repr(app.dataframe[0].value)
    assert "session_id" not in rendered and "ua_hash" not in rendered
    assert "private-session-id" not in rendered and "private-agent-hash" not in rendered
    app.checkbox(key="adm-session-confirm").check().run()
    app.button(key="adm-session-signout").click().run()
    with engine.connect() as conn:
        assert conn.execute(select(sessions)).all() == []
    assert audit_actions(engine).count("sign_out_everywhere") == 1


def test_project_view_stays_separate_and_clears_on_close_or_tab_change(monkeypatch, tmp_path):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu")
    student_project = Project.new("Student work")
    student_project.messages.append(Message("user", "private student sentence", "topic_gap"))
    with engine.begin() as conn:
        conn.execute(insert(projects).values(
            owner_email="student@example.edu", id=student_project.id, name=student_project.name,
            stage_id=student_project.current_stage_id, progress=0,
            data_json=json.dumps(student_project.to_dict()), memory_md="", updated_at=now_text(),
        ))
    app = page_app(monkeypatch, tmp_path, store, language="vi", initial_tab="projects")
    own_project = Project.new("Admin's own project")
    app.session_state["project"] = own_project
    app.run()
    app.checkbox(key="adm-project-reason").check().run()
    app.button(key="adm-view-button").click().run()
    assert app.session_state["project"].id == own_project.id
    assert "private student sentence" in app.session_state["adm-view"]
    assert "Lĩnh vực" in app.session_state["adm-view"]
    assert any("private student sentence" in item.value for item in app.code)
    assert [row["owner_email"] for row in admin.list_project_meta(store, "admin@example.edu")] == [
        "student@example.edu"
    ]

    app.button(key="adm-view-close").click().run()
    assert "adm-view" not in app.session_state
    app.checkbox(key="adm-project-reason").check().run()
    app.button(key="adm-view-button").click().run()
    assert "adm-view" in app.session_state
    # The keyed tabs invoke this same callback on a real tab change.
    path = tmp_path / "admin-tab-change-test.py"
    path.write_text(
        "import streamlit as st\n"
        "from mentor.ui.admin import _tab_changed\n"
        "st.button('change tab', on_click=_tab_changed)\n",
        encoding="utf-8",
    )
    tab_change = AppTest.from_file(str(path))
    tab_change.session_state["adm-view"] = "student markdown"
    tab_change.run()
    tab_change.button[0].click().run()
    assert "adm-view" not in tab_change.session_state


def test_viewed_project_is_not_saved_into_admin_project_by_app_autosave(monkeypatch, tmp_path):
    from test_hosted_core import _hosted_test_app, user

    db_url = f"sqlite:///{tmp_path / 'project-autosave.db'}"
    engine = create_engine(db_url)
    migrate(engine)
    store = AccountStore(engine)
    store.put_user(user("student@example.edu"))
    student_project = Project.new("Student work")
    student_project.messages.append(Message("user", "distinctive student's paragraph", "topic_gap"))
    with engine.begin() as conn:
        conn.execute(insert(projects).values(
            owner_email="student@example.edu", id=student_project.id, name=student_project.name,
            stage_id=student_project.current_stage_id, progress=0,
            data_json=json.dumps(student_project.to_dict()), memory_md="", updated_at=now_text(),
        ))
    app = _hosted_test_app(
        AppTest, monkeypatch, db_url, "admin@example.edu", admin_emails=["admin@example.edu"]
    ).run()
    assert not app.exception
    own_project_id = app.session_state["project"].id
    app.switch_page("mentor/pages/admin.py").run()
    app.session_state["adm-tab"] = STRINGS["en"]["admin.tab.projects"]
    app.run()
    app.selectbox(key="adm-project").select(("student@example.edu", student_project.id)).run()
    app.checkbox(key="adm-project-reason").check().run()
    app.button(key="adm-view-button").click().run()

    # app.py runs its normal autosave after the admin page callback reruns.
    assert app.session_state["project"].id == own_project_id
    with engine.connect() as conn:
        owner_projects = conn.execute(
            select(projects.c.id, projects.c.data_json).where(projects.c.owner_email == "admin@example.edu")
        ).all()
        saved_student = conn.execute(
            select(projects.c.data_json).where(
                projects.c.owner_email == "student@example.edu", projects.c.id == student_project.id
            )
        ).scalar_one()
    assert {row.id for row in owner_projects} == {own_project_id}
    assert all("distinctive student's paragraph" not in row.data_json for row in owner_projects)
    assert "distinctive student's paragraph" in saved_student


def test_settings_forms_save_audit_validate_and_hide_owner_key(monkeypatch, tmp_path):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    secret = "sk-super-secret-test-value"
    app = page_app(
        monkeypatch, tmp_path, store, secrets={"llm_keys": {"deepseek": secret}}
    )
    select_tab(app, "settings")
    rendered_tree = " ".join(
        [*(item.value for item in app.json), *(item.value for item in app.markdown),
         *(item.value for item in app.caption), *(item.value for item in app.code),
         *(frame.value.to_string() for frame in app.dataframe)]
    )
    assert "configured" in rendered_tree.casefold()
    assert secret not in rendered_tree
    info_table = app.dataframe[-1].value.to_string()
    assert "DeepSeek: configured" in info_table
    assert "input $0.30" in info_table.casefold() and "output $1.20" in info_table.casefold()

    app.toggle(key="adm-maintenance-on").set_value(True)
    app.text_area(key="adm-maintenance-message").set_value("Planned maintenance")
    next(button for button in app.button if "adm-maintenance-form" in button.proto.form_id).click().run()
    saved = admin.get_settings(store, "admin@example.edu")
    assert saved["maintenance"] == {"on": True, "message": "Planned maintenance"}
    app.radio(key="adm-default-policy").set_value("owner")
    app.number_input(key="adm-default-quota").set_value(350000)
    next(button for button in app.button if "adm-defaults-form" in button.proto.form_id).click().run()
    saved = admin.get_settings(store, "admin@example.edu")
    assert saved["defaults"] == {"key_policy": "owner", "monthly_token_quota": 350000}
    assert audit_actions(engine).count("set_maintenance") == 1
    assert audit_actions(engine).count("set_defaults") == 1

    # max_chars blocks this in the real widget, so exercise its callback validation boundary.
    path = tmp_path / "admin-invalid-setting-test.py"
    path.write_text(
        "import streamlit as st\n"
        "from mentor.ui.admin import _callback\n"
        "st.button('validate', on_click=_callback, args=('set_maintenance', (True, 'x' * 301)))\n"
        "if st.session_state.get('adm-message'): st.error(st.session_state['adm-message'][1])\n",
        encoding="utf-8",
    )
    invalid = AppTest.from_file(str(path))
    invalid.session_state["adm-store"] = store
    invalid.session_state["adm-cfg"] = load_config()
    invalid.session_state["_hosted_email"] = "admin@example.edu"
    invalid.session_state["ui_language"] = "en"
    invalid.run()
    invalid.button[0].click().run()
    assert any(t("admin.invalid_maintenance") in item.value for item in invalid.error)


def test_usage_tab_shows_localized_empty_state(monkeypatch, tmp_path):
    _, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    for language in ("en", "vi"):
        app = page_app(monkeypatch, tmp_path, store, language=language, initial_tab="usage")
        assert not app.exception
        assert any(STRINGS[language]["admin.no_requests"] in item.value for item in app.info)


def test_audit_tab_survives_unknown_actions_and_invalid_details(monkeypatch, tmp_path):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    with engine.begin() as conn:
        conn.execute(insert(audit), [
            {
                "ts": now_text(), "admin_email": "admin@example.edu", "action": "future_action",
                "target": "x", "detail": "not-json",
            },
            {
                "ts": now_text(), "admin_email": "admin@example.edu", "action": "new_action",
                "target": "y", "detail": "null",
            },
        ])
    app = page_app(monkeypatch, tmp_path, store, initial_tab="audit")
    assert not app.exception
    rendered = " ".join(frame.value.to_string() for frame in app.dataframe)
    assert "future_action" in rendered and "not-json" in rendered and "None" in rendered


def test_dashboard_number_columns_use_human_formats(monkeypatch, tmp_path):
    import streamlit as st

    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu")
    today = datetime.now(UTC).date().isoformat()
    with engine.begin() as conn:
        conn.execute(insert(usage).values(
            email="student@example.edu", ts=f"{today}T12:00:00+00:00", provider="deepseek",
            model="deepseek-flash", key_source="owner", input_tokens=12500, output_tokens=7500,
            estimated=False, ok=False, error_kind="provider_error",
        ))
        conn.execute(insert(practice_attempts).values(
            email="student@example.edu", attempt_id="a" * 32, ts=f"{today}T12:00:00+00:00",
            mode="drill", item_id="item", skill="contractions", score=75, passed=True,
            issue_kinds="[]", seconds=5,
        ))
    original = st.dataframe
    configs = []

    def capture(frame, *args, **kwargs):
        configs.append(kwargs.get("column_config", {}))
        return original(frame, *args, **kwargs)

    monkeypatch.setattr(st, "dataframe", capture)
    app = page_app(monkeypatch, tmp_path, store)
    users_formats = {
        label: column["type_config"]["format"]
        for config in configs
        for label, column in config.items()
        if column.get("type_config")
    }
    assert users_formats[t("admin.quota")] == "%,d"
    assert users_formats[t("admin.tokens_used")] == "%,d"

    configs.clear()
    select_tab(app, "usage")
    usage_formats = [
        column["type_config"]["format"]
        for config in configs
        for column in config.values()
        if column.get("type_config")
    ]
    assert "%,d" in usage_formats and "percent" in usage_formats and "$%.4f" in usage_formats

    configs.clear()
    select_tab(app, "practice")
    practice_formats = [
        column["type_config"]["format"]
        for config in configs
        for column in config.values()
        if column.get("type_config")
    ]
    assert "%,d" in practice_formats and "%.1f%%" in practice_formats


def test_every_admin_tab_renders_in_both_languages(monkeypatch, tmp_path):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu", name="Learner")
    today = datetime.now(UTC).date().isoformat()
    project = Project.new("Student project")
    with engine.begin() as conn:
        conn.execute(insert(projects).values(
            owner_email="student@example.edu", id=project.id, name=project.name,
            stage_id=project.current_stage_id, progress=0, data_json=json.dumps(project.to_dict()),
            memory_md="", updated_at=now_text(),
        ))
        conn.execute(insert(usage).values(
            email="student@example.edu", ts=f"{today}T12:00:00+00:00", provider="deepseek",
            model="deepseek-flash", key_source="owner", input_tokens=100, output_tokens=50,
            estimated=False, ok=True, error_kind=None,
        ))
        conn.execute(insert(practice_attempts), [
            {
                "email": "student@example.edu", "attempt_id": f"{number:032d}",
                "ts": timestamp, "mode": "drill", "item_id": f"item-{number}",
                "skill": skill, "score": 80, "passed": True, "issue_kinds": '["grammar"]', "seconds": 10,
            }
            for number, (skill, timestamp) in enumerate(
                (("contractions", f"{today}T12:00:00+00:00"), ("cohesion", None),
                 ("vocab", "bad-date"), ("register", "")),
                1,
            )
        ])
    admin.set_defaults(store, "admin@example.edu", "student", 200000)
    untranslated = re.compile(r"(?:admin|nav|gym\.skill)\.[a-z_]+")
    for language in ("en", "vi"):
        for tab in ("users", "sessions", "usage", "projects", "practice", "audit", "settings"):
            # Fresh state keeps AppTest's localized formatted widgets independent by tab.
            app = page_app(monkeypatch, tmp_path, store, language=language, initial_tab=tab)
            assert not app.exception
            if tab == "practice":
                app.selectbox(key="adm-practice-user").select("student@example.edu").run()
                assert not app.exception
                frames = [frame.value.to_string() for frame in app.dataframe]
                assert all(skill in " ".join(frames) for skill in ("cohesion", "vocab", "register"))
                assert "—" in " ".join(frames)
            visible = " ".join(
                element.value for group in (
                    app.title, app.header, app.subheader, app.markdown, app.caption, app.info,
                    app.error, app.warning, app.success, app.text, app.code,
                ) for element in group if isinstance(element.value, str)
            )
            assert not untranslated.search(visible), (language, tab, visible)
            if tab == "usage":
                headings = " ".join(item.value for item in app.markdown)
                assert STRINGS[language]["admin.tokens_day"] in headings
                assert STRINGS[language]["admin.per_model"] in headings
                usage_titles = {
                    STRINGS[language]["admin.tokens_day"],
                    STRINGS[language]["admin.per_model"],
                }
                assert not any(
                    item.value in usage_titles for item in app.subheader
                )


@pytest.mark.parametrize("last_seen", ["not-a-timestamp", "2026-11-02T12:00:00"])
def test_bad_session_timestamps_are_contained_to_sessions_tab(monkeypatch, tmp_path, last_seen):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    with engine.begin() as conn:
        conn.execute(insert(sessions).values(
            email="admin@example.edu", session_id="s", login_iat=1, device_label="Browser",
            ua_hash="hash", started_at=now_text(), last_seen=last_seen,
        ))
    app = page_app(monkeypatch, tmp_path, store, initial_tab="sessions")
    assert not app.exception
    assert any(t("admin.tab_data_error") in item.value for item in app.error)
    select_tab(app, "users")
    assert any(frame.value[t("admin.email")].eq("admin@example.edu").any() for frame in app.dataframe)


def test_bad_expiry_is_contained_to_users_tab(monkeypatch, tmp_path):
    _, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu", expiry="not-a-date")
    app = page_app(monkeypatch, tmp_path, store, initial_tab="users")
    app.selectbox(key="adm-edit-email").select("student@example.edu").run()
    assert not app.exception
    assert any(t("admin.tab_data_error") in item.value for item in app.error)
    select_tab(app, "sessions")
    assert not app.exception


@pytest.mark.parametrize("stored", ["not-json", "[1,2]", "{}"])
@pytest.mark.parametrize("name", ["maintenance", "defaults"])
def test_bad_settings_values_use_safe_defaults(monkeypatch, tmp_path, name, stored):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    with engine.begin() as conn:
        conn.execute(insert(app_settings).values(name=name, value_json=stored, updated_at=now_text()))
    app = page_app(monkeypatch, tmp_path, store, initial_tab="settings")
    assert not app.exception
    assert not any(t("admin.tab_data_error") in item.value for item in app.error)
    assert len(app.dataframe) >= 1
    select_tab(app, "users")
    assert not app.exception
    assert admin.get_settings(store, "admin@example.edu")[name] is not None


def test_tab_error_boundary_logs_type_only_and_reraises_control_flow(monkeypatch, caplog):
    from streamlit.runtime.scriptrunner_utils.exceptions import (
        RerunException,
        ScriptControlException,
        StopException,
    )
    from streamlit.runtime.scriptrunner_utils.script_requests import RerunData

    monkeypatch.setattr(admin_ui.st, "error", lambda message: None)
    with caplog.at_level("ERROR"):
        admin_ui._render_tab_safely("users", lambda: (_ for _ in ()).throw(ValueError("private message")))
    assert "ValueError" in caplog.text and "private message" not in caplog.text
    assert "private message" not in caplog.text
    for signal in (StopException(), RerunException(RerunData())):
        with pytest.raises(ScriptControlException):
            admin_ui._render_tab_safely(
                "users", lambda signal=signal: (_ for _ in ()).throw(signal)
            )


def test_usage_estimated_columns_csv_and_card_headings(monkeypatch, tmp_path):
    from mentor.ui.admin_usage import usage_csv

    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu")
    today = datetime.now(UTC).date().isoformat()
    with engine.begin() as conn:
        conn.execute(insert(usage).values(
            email="student@example.edu", ts=f"{today}T12:00:00+00:00", provider="deepseek",
            model="unpriced-model", key_source="owner", input_tokens=100, output_tokens=50,
            estimated=True, ok=True, error_kind=None,
        ))
    app = page_app(monkeypatch, tmp_path, store, initial_tab="usage")
    assert not app.exception
    rendered = " ".join(frame.value.to_string() for frame in app.dataframe)
    assert "Estimated" in rendered and "1" in rendered
    heading_markup = " ".join(item.value for item in app.markdown)
    for title in ("Tokens per day", "Tokens by user (top 10)", "Per model", "Per user per day"):
        assert f'class="admin-card-title">{title}</div>' in heading_markup
    csv_text = usage_csv([{"email": "u", "cost": None, "estimated": 1}])
    assert "estimated" in csv_text and ",,1" in csv_text


def test_nullable_practice_skill_displays_unknown_label(monkeypatch, tmp_path):
    engine, store = make_store()
    add_user(store, "admin@example.edu", role="admin")
    add_user(store, "student@example.edu")
    with engine.begin() as conn:
        conn.execute(insert(practice_attempts).values(
            email="student@example.edu", attempt_id="n" * 32, ts=now_text(), mode="drill",
            item_id="item", skill=None, score=50, passed=False, issue_kinds="[]", seconds=1,
        ))
    for language, label in (("en", "Unknown skill"), ("vi", "Kỹ năng chưa xác định")):
        app = page_app(monkeypatch, tmp_path, store, language=language, initial_tab="practice")
        app.selectbox(key="adm-practice-user").select("student@example.edu").run()
        assert not app.exception
        assert label in " ".join(frame.value.to_string() for frame in app.dataframe)
