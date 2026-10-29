from html import escape
from pathlib import Path

from streamlit.testing.v1 import AppTest

from mentor.ui.cards import progress_ring_svg


def setup_app(tmp_path, monkeypatch, *, provider="deepseek", key_present=False):
    root = Path(__file__).resolve().parents[1]
    config_text = (root / "config.toml").read_text(encoding="utf-8")
    config_text = config_text.replace('provider = "deepseek"', f'provider = "{provider}"')
    config_text = config_text.replace(
        'projects_dir = "projects"', f'projects_dir = "{tmp_path / "projects"}"'
    )
    config_path = tmp_path / "config.toml"
    config_path.write_text(config_text, encoding="utf-8")
    (tmp_path / "system_prompt.txt").write_text(
        (root / "system_prompt.txt").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setenv("MENTOR_CONFIG", str(config_path))
    monkeypatch.setenv("MENTOR_SKIP_DOTENV", "1")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    if key_present:
        monkeypatch.setenv("DEEPSEEK_API_KEY", "existing-deepseek-key")
    return AppTest.from_file(root / "app.py").run()


def test_progress_ring_clamps_and_escapes() -> None:
    svg = progress_ring_svg(120, '<Guest & "Friend">')
    assert "100%" in svg
    assert escape('<Guest & "Friend">') in svg
    assert progress_ring_svg(-4, "Progress").count("0%") >= 1


def test_app_runs_without_key_and_stage_button_works(tmp_path, monkeypatch) -> None:
    app = setup_app(tmp_path, monkeypatch)
    assert not app.exception
    assert any("Research mentor chat" in item.value for item in app.markdown)
    assert any("DEEPSEEK_API_KEY" in item.value for item in app.markdown)
    assistant_title = next(item.value for item in app.markdown if "Writing assistant" in item.value)
    assert ":material" not in assistant_title
    summary_text = " ".join(item.value for item in app.markdown)
    assert all(label in summary_text for label in ("Field", "Topic", "Level", "Target journal", "Deadline"))
    assert "Not set yet" in summary_text
    app.button(key="stage-literature_review").click().run()
    assert not app.exception
    assert any("Stage 3 · Literature review" in item.value for item in app.markdown)


def test_model_dropdown_default_switch_and_provider_key_hint(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    assert not app.exception
    assert app.session_state["llm_provider"] == "deepseek"
    assert "DeepSeek Flash" in app.selectbox(key="llm_provider").options

    app.session_state["chat_client"] = object()
    app.selectbox(key="llm_provider").select("Claude Haiku 5.5").run()
    assert app.session_state["llm_provider"] == "anthropic"
    assert "chat_client" not in app.session_state
    assert "ANTHROPIC_API_KEY" in "\n".join(item.value for item in app.markdown)


def test_sidebar_key_status_updates_on_each_run(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    assert any(item.key == "api_key_input" for item in app.text_input)

    monkeypatch.setenv("DEEPSEEK_API_KEY", "key-added-in-another-tab")
    app.run()
    assert any(button.label == "Forget key" for button in app.button)
    assert not any(item.key == "api_key_input" for item in app.text_input)

    monkeypatch.delenv("DEEPSEEK_API_KEY")
    app.run()
    assert any(item.key == "api_key_input" for item in app.text_input)


def test_sidebar_key_save_and_forget_are_not_rendered(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    secret = "sk-test-in-app-secret-8765"
    app.text_input(key="api_key_input").set_value(secret)
    app.button(key="FormSubmitter:api-key-form-Save key").click().run()
    assert not app.exception
    assert "DEEPSEEK_API_KEY=" + secret in (tmp_path / ".env").read_text()
    assert not app.chat_input[0].disabled
    rendered = "\n".join(
        item.value
        for group in (app.markdown, app.caption, app.error, app.warning, app.text_input)
        for item in group
    )
    assert secret not in rendered
    assert all(item.value != secret for item in app.text_input)
    assert any(button.label == "Forget key" for button in app.button)
    captions = "\n".join(item.value for item in app.caption)
    assert "Key loaded from DEEPSEEK_API_KEY" in captions
    assert "Press Enter to save" not in captions

    app.session_state["chat_error"] = {"message": "old error", "retryable": False}
    app.button(key="forget-key").click().run()
    assert not app.exception
    assert app.session_state["chat_error"] is None
    assert "DEEPSEEK_API_KEY" not in (tmp_path / ".env").read_text()
    assert "DEEPSEEK_API_KEY" in "\n".join(item.value for item in app.markdown)
