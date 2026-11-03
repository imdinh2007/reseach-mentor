"""Render the user-facing pages in both languages without making model calls."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from streamlit.testing.v1 import AppTest

from mentor.hosted.accounts import AccountStore, now_text
from mentor.i18n import STRINGS

ROOT = Path(__file__).resolve().parents[1]
PAGE_PATHS = {
    "mentor": "mentor/pages/mentor.py",
    "gym": "mentor/pages/gym.py",
    "progress": "mentor/pages/progress.py",
    "guide": "mentor/pages/guide.py",
}


def rendered_strings(app):
    """Collect visible labels and bodies from Streamlit's AppTest element tree."""
    found = []

    def walk(value):
        if isinstance(value, dict):
            for child in value.values():
                walk(child)
            return
        for attribute in ("value", "label", "help", "placeholder", "options"):
            item = getattr(value, attribute, None)
            if item is not None and not isinstance(item, (list, tuple)):
                found.append(str(item))
            elif isinstance(item, (list, tuple)):
                found.extend(str(option) for option in item)
        children = getattr(value, "children", None)
        if isinstance(children, dict):
            for child in children.values():
                walk(child)

    walk(app._tree.root.children)
    return found


def assert_clean_render(app):
    assert not app.exception, app.exception
    assert not app.error, [item.value for item in app.error]
    keys = set(STRINGS["en"])
    pattern = re.compile(r"\b[a-z0-9_]+(?:\.[a-z0-9_]+)+\b", re.IGNORECASE)
    leaked = {
        match
        for text in rendered_strings(app)
        for match in pattern.findall(text)
        if match in keys
    }
    assert not leaked, f"raw translation keys rendered: {sorted(leaked)}"


def localized_headings(app):
    heading = re.compile(r"<h[1-6]\b|^#{1,6}\s", re.IGNORECASE)
    return tuple(text for text in rendered_strings(app) if heading.search(text))


def _local_app(language, name, tmp_path, monkeypatch):
    projects_dir = tmp_path / f"projects-{name}"
    config_text = (ROOT / "config.toml").read_text(encoding="utf-8").replace(
        'projects_dir = "projects"', f'projects_dir = "{projects_dir}"'
    )
    config_path = tmp_path / f"config-{name}.toml"
    config_path.write_text(config_text, encoding="utf-8")
    (tmp_path / "system_prompt.txt").write_text(
        (ROOT / "system_prompt.txt").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setenv("MENTOR_CONFIG", str(config_path))
    app = AppTest.from_file(ROOT / "app.py", default_timeout=30)
    app.session_state["ui_language"] = language
    return app


@pytest.mark.parametrize(
    ("area", "mode"),
    [
        ("plan", "chooser"), ("plan", "mixed"), ("plan", "planner"),
        ("qual", "approaches"), ("qual", "interview"), ("qual", "transcripts"),
        ("qual", "coding"), ("qual", "agreement"), ("qual", "trust"),
        ("quant", "chooser"), ("quant", "tests"), ("quant", "power"), ("quant", "analysis"),
        ("quant", "survey"),
    ],
)
@pytest.mark.parametrize("language", ("en", "vi"))
def test_methods_lab_modes_have_clean_bilingual_renders(area, mode, language, tmp_path, monkeypatch):
    app = _local_app(language, f"methods-{area}-{mode}-{language}", tmp_path, monkeypatch)
    app.session_state["methods-area"] = area
    app.session_state[f"methods-mode-{area}"] = mode
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    assert_clean_render(app)


@pytest.mark.parametrize("view", ("code", "memos", "themes", "views"))
@pytest.mark.parametrize("language", ("en", "vi"))
def test_methods_lab_coding_views_have_clean_bilingual_renders(view, language, tmp_path, monkeypatch):
    app = _local_app(language, f"coding-{view}-{language}", tmp_path, monkeypatch)
    app.session_state["methods-area"] = "qual"
    app.session_state["methods-mode-qual"] = "coding"
    app.run()
    app.session_state.project.current_stage_id = "methodology"
    app.run()
    app.segmented_control(key="methods-coding-view").set_value(view).run()
    assert_clean_render(app)


@pytest.mark.parametrize("mode", ("cards", "gapfill", "phrases", "weak", "daily"))
@pytest.mark.parametrize("language", ("en", "vi"))
def test_writing_gym_modes_have_clean_bilingual_renders(mode, language, tmp_path, monkeypatch):
    app = _local_app(language, f"gym-{mode}-{language}", tmp_path, monkeypatch)
    app.switch_page(PAGE_PATHS["gym"])
    app.run()
    app.segmented_control(key="gym-mode").set_value(mode).run()
    assert_clean_render(app)


@pytest.mark.parametrize("language", ("en", "vi"))
def test_outline_references_budget_radio_has_clean_render(language, tmp_path, monkeypatch):
    app = _local_app(language, f"outline-references-{language}", tmp_path, monkeypatch)
    app.session_state.project.current_stage_id = "outline"
    app.session_state.project.stage_work["outline"] = {
        "paper_type": "empirical_imrad",
        "budget_source": "guide",
        "word_limit": 1000,
    }
    app.session_state.reference_structures = {
        "smoke-reference": {"level": "full", "sections": [{"role": "methods", "words": 100}]}
    }
    app.run()
    budget_source = app.radio(key="sw5-budget-source")
    budget_source.set_value(budget_source.options[1]).run()
    assert_clean_render(app)


@pytest.mark.parametrize(("kind", "source", "style"), [
    ("diagnostics", "paste", None),
    ("diagnostics", "selected_part", None),
    ("citations", "paste", None),
    ("citations", "selected_part", None),
    ("citations", None, "author-year"),
    ("citations", None, "numeric"),
])
@pytest.mark.parametrize("language", ("en", "vi"))
def test_revision_radio_branches_have_clean_renders(kind, source, style, language, tmp_path, monkeypatch):
    app = _local_app(language, f"revision-{kind}-{source}-{style}-{language}", tmp_path, monkeypatch)
    app.session_state.project.current_stage_id = "revision"
    if source == "selected_part":
        app.session_state["draft"] = {
            "filename": "smoke.txt",
            "kind": "text",
            "text": "A first paragraph for the revision view.\n\nA second paragraph.",
            "char_count": 60,
            "word_count": 10,
            "truncated": False,
            "page_limited": False,
            "sha256": "smoke",
        }
    app.run()
    if source:
        app.radio(key=f"sw7-source-{kind}").set_value(source).run()
    if style:
        app.radio(key="sw7-citation-style").set_value(style).run()
    assert_clean_render(app)


@pytest.mark.parametrize("page_key", tuple(PAGE_PATHS))
def test_local_navigation_pages_and_workspaces_smoke(page_key, tmp_path, monkeypatch):
    headings_by_language = {}
    for language in ("en", "vi"):
        app = _local_app(language, f"{page_key}-{language}", tmp_path, monkeypatch)
        app.run()
        if page_key != "mentor":
            app.switch_page(PAGE_PATHS[page_key]).run()
        assert_clean_render(app)

        page_names = {page["page_name"] for page in app._registered_pages.values()}
        assert STRINGS[language][f"nav.{page_key}"] in page_names
        headings_by_language[language] = localized_headings(app)

        if page_key == "mentor":
            # Each workspace starts in its own fresh session, as students do when choosing a stage.
            for stage in (
                "topic_gap", "research_questions", "literature_review", "methodology",
                "outline", "drafting", "revision", "submission",
            ):
                workspace = _local_app(language, f"{stage}-{language}", tmp_path, monkeypatch)
                workspace.session_state.project.current_stage_id = stage
                if stage == "methodology":
                    workspace.session_state.project.methods.approach = "quantitative"
                    workspace.session_state["sw-methodology-tab"] = STRINGS[language]["sw4.tab_lab"]
                if stage == "drafting":
                    workspace.session_state.project.stage_work["outline"] = {
                        "paper_type": "empirical_imrad",
                        "sections": [
                            {
                                "id": "smoke-methods",
                                "heading": "Methods",
                                "target_words": 100,
                                "type_section_id": "methods",
                            }
                        ],
                    }
                workspace.run()
                assert_clean_render(workspace)
                if stage == "drafting":
                    workspace.session_state["sw6-drafting-tab"] = STRINGS[language]["drafting.tab.moves"]
                    workspace.run()
                    assert workspace.checkbox(key="sw6-move-smoke-methods-0")
                    assert_clean_render(workspace)
                    workspace.session_state["sw6-drafting-tab"] = STRINGS[language]["drafting.tab.log"]
                    workspace.run()
                    assert workspace.text_input(key="sw6-log-note")
                    assert_clean_render(workspace)
                if stage == "methodology":
                    headings_by_language[language] = localized_headings(workspace)
                    assert workspace.session_state["sw-methodology-tab"] == STRINGS[language]["sw4.tab_lab"]
    assert headings_by_language["en"] != headings_by_language["vi"]


@pytest.mark.parametrize("language", ("en", "vi"))
def test_drafting_moves_and_log_render_with_outline(language, tmp_path, monkeypatch):
    app = _local_app(language, f"drafting-outline-{language}", tmp_path, monkeypatch)
    app.session_state.project.current_stage_id = "drafting"
    app.session_state.project.stage_work["outline"] = {
        "paper_type": "empirical_imrad",
        "sections": [
            {
                "id": "smoke-methods",
                "heading": "Methods",
                "target_words": 100,
                "type_section_id": "methods",
            }
        ],
    }
    app.run()

    app.session_state["sw6-drafting-tab"] = STRINGS[language]["drafting.tab.moves"]
    app.run()
    assert app.checkbox(key="sw6-move-smoke-methods-0")
    assert_clean_render(app)
    app.session_state["sw6-drafting-tab"] = STRINGS[language]["drafting.tab.log"]
    app.run()
    assert app.text_input(key="sw6-log-note")
    assert_clean_render(app)


def _hosted_app(
    raw_app,
    monkeypatch,
    tmp_path,
    language,
    *,
    email=None,
    admin=False,
    active_tab=None,
    signed_out=False,
    auth=True,
):
    import mentor.hosted.authorization as authorization
    import mentor.hosted.gate as gate
    from mentor.storage.migrations import migrate

    email = email if email is not None else ("teacher@example.edu" if admin else "student@example.edu")
    database_url = f"sqlite:///{tmp_path / (language + '-' + email.split('@')[0] + '.db')}"
    engine = create_engine(database_url)
    migrate(engine)
    accounts = AccountStore(engine)
    if admin or email == "student@example.edu" and active_tab is not None:
        now = now_text()
        accounts.put_user(
            {
                "email": email,
                "name": "Test user",
                "role": "admin" if admin else "student",
                "status": "active",
                "expires_at": None,
                "key_policy": "student",
                "monthly_token_quota": 1000,
                "sessions_revoked_before": 0,
                "created_at": now,
                "updated_at": now,
            }
        )
    engine.dispose()

    current = None if signed_out else SimpleNamespace(email=email, name="Test user", login_iat=100)
    monkeypatch.setattr(gate, "current_identity", lambda: current)
    monkeypatch.setattr(gate, "current_session_id", lambda: "smoke-session")
    monkeypatch.setattr(gate, "user_agent_info", lambda: ("AppTest", "a" * 16))
    monkeypatch.setattr(
        authorization,
        "secret_section",
        lambda name: {"emails": [email]} if name == "admin" and admin else {},
    )
    app = raw_app.from_file(ROOT / "app.py", default_timeout=30)
    app.secrets = {
        "deploy": {"mode": "hosted"},
        "auth": {
            "redirect_uri": "https://example.test/oauth2callback",
            "client_id": "smoke-client",
            "client_secret": "smoke-secret",
            "cookie_secret": "c" * 64,
            "server_metadata_url": "https://accounts.google.com/.well-known/openid-configuration",
        },
        "database": {"url": database_url},
        "admin": {"emails": [email] if admin else []},
    }
    if not auth:
        del app.secrets["auth"]
    app.session_state["ui_language"] = language
    if active_tab:
        app.session_state["adm-tab"] = STRINGS[language][f"admin.tab.{active_tab}"]
    return app.run()


@pytest.mark.parametrize("language", ("en", "vi"))
@pytest.mark.parametrize("state", ("signed_out", "not_allowed", "student"))
def test_hosted_gate_cards_and_student_page_smoke(raw_app, monkeypatch, tmp_path, language, state):
    if state == "signed_out":
        app = _hosted_app(raw_app, monkeypatch, tmp_path, language, signed_out=True)
    elif state == "not_allowed":
        app = _hosted_app(raw_app, monkeypatch, tmp_path, language, email="outsider@example.edu")
    else:
        app = _hosted_app(
            raw_app, monkeypatch, tmp_path, language, email="student@example.edu", active_tab="users"
        )
    assert_clean_render(app)
    texts = rendered_strings(app)
    if state == "signed_out":
        assert STRINGS[language]["hosted.sign_in"] in texts
        assert any(STRINGS[language]["welcome.title"] in text for text in texts)
    elif state == "not_allowed":
        assert STRINGS[language]["hosted.access_title"] in texts
    else:
        page_names = {page["page_name"] for page in app._registered_pages.values()}
        assert STRINGS[language]["nav.mentor"] in page_names


@pytest.mark.parametrize("language", ("en", "vi"))
@pytest.mark.parametrize("tab", ("users", "sessions", "usage", "projects", "practice", "audit", "settings"))
def test_hosted_admin_tabs_smoke(raw_app, monkeypatch, tmp_path, language, tab):
    app = _hosted_app(
        raw_app, monkeypatch, tmp_path, language, email="teacher@example.edu", admin=True, active_tab=tab
    )
    app.switch_page("mentor/pages/admin.py").run()
    assert_clean_render(app)
    page_names = {page["page_name"] for page in app._registered_pages.values()}
    assert STRINGS[language]["nav.admin"] in page_names
    assert STRINGS[language][f"admin.tab.{tab}"] in rendered_strings(app)


@pytest.mark.parametrize("language", ("en", "vi"))
def test_signed_out_welcome_page_offers_three_sign_in_buttons(raw_app, monkeypatch, tmp_path, language):
    app = _hosted_app(raw_app, monkeypatch, tmp_path, language, signed_out=True)
    assert_clean_render(app)
    keys = {button.key for button in app.button}
    assert {"welcome-signin-top", "welcome-signin", "welcome-signin-bottom"} <= keys
    assert "hosted-signin" not in keys
    page = "\n".join(rendered_strings(app))
    for key in ("welcome.features.title", "welcome.how.title", "welcome.about.title", "welcome.cta.how"):
        assert STRINGS[language][key] in page
    # The mock address bar shows the deployed host from [auth].redirect_uri.
    assert "example.test" in page
    # Signed-out visitors never reach the app's pages or sidebar.
    page_names = {page_info["page_name"] for page_info in (app._registered_pages or {}).values()}
    assert STRINGS[language]["nav.mentor"] not in page_names


def test_signed_out_welcome_page_without_auth_secrets_shows_setup_error(raw_app, monkeypatch, tmp_path):
    app = _hosted_app(raw_app, monkeypatch, tmp_path, "en", signed_out=True, auth=False)
    assert not app.exception, app.exception
    assert [item.value for item in app.error] == [STRINGS["en"]["hosted.auth_missing"]]
    assert not [button for button in app.button if button.key.startswith("welcome-signin")]
