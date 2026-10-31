from html import escape
from pathlib import Path

from streamlit.testing.v1 import AppTest

from mentor.config import load_config
from mentor.llm.context import build_messages
from mentor.models import Message, ProjectDetails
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
    assert app.session_state.editing_details
    labels = {item.label for group in (app.text_input, app.text_area, app.selectbox) for item in group}
    assert {"Field", "Research topic", "Academic level"} <= labels
    app.button(key="stage-literature_review").click().run()
    assert not app.exception
    assert any("Stage 3 of 8 · Literature review" in item.value for item in app.markdown)


def test_model_dropdown_default_switch_and_provider_key_hint(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    assert not app.exception
    assert app.session_state["llm_provider"] == "deepseek"
    assert "DeepSeek Flash (no key)" in app.selectbox(key="llm-provider-en").options

    app.session_state["chat_client"] = object()
    app.selectbox(key="llm-provider-en").select("Claude Haiku 5.5 (no key)").run()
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

    app.session_state["chat_error"] = {"key": "error.rate_limit", "params": {}, "retryable": False}
    app.button(key="forget-key").click().run()
    assert not app.exception
    assert app.session_state["chat_error"] is None
    assert "DEEPSEEK_API_KEY" not in (tmp_path / ".env").read_text()
    assert "DEEPSEEK_API_KEY" in "\n".join(item.value for item in app.markdown)


def test_provider_selection_survives_key_status_label_changes(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    app.selectbox(key="ui_language").select("vi").run()
    app.selectbox(key="llm-provider-vi").select("Claude Haiku 5.5 (chưa có key)").run()
    assert app.session_state.llm_provider == "anthropic"

    app.text_input(key="api_key_input").set_value("sk-test-anthropic-key")
    app.button(key="FormSubmitter:api-key-form-Lưu key").click().run()
    assert not app.exception
    assert app.session_state.llm_provider == "anthropic"
    assert app.selectbox(key="llm-provider-vi").value == "Claude Haiku 5.5"

    app.button(key="header-cta").click().run()
    assert app.session_state.llm_provider == "anthropic"
    assert app.selectbox(key="llm-provider-vi").value == "Claude Haiku 5.5"

    app.button(key="forget-key").click().run()
    assert app.session_state.llm_provider == "anthropic"
    assert app.selectbox(key="llm-provider-vi").value == "Claude Haiku 5.5 (chưa có key)"

    app.button(key="header-cta").click().run()
    assert app.session_state.llm_provider == "anthropic"
    assert app.selectbox(key="llm-provider-vi").value == "Claude Haiku 5.5 (chưa có key)"


def test_language_switch_localizes_ui_but_keeps_messages_and_model_context(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch, key_present=True)
    project = app.session_state.project
    project.details = ProjectDetails("Biology", "Plant growth", "masters")
    project.messages.extend(
        [
            Message("user", "My exact question?", "topic_gap"),
            Message("assistant", "My exact answer.", "topic_gap"),
        ]
    )
    app.run()
    english_messages = [m.content for m in project.messages]
    cfg = load_config(Path(__file__).resolve().parents[1] / "config.toml")
    english_context = build_messages(system_prompt="prompt", project=project, cfg=cfg)
    app.selectbox(key="ui_language").select("vi").run()

    assert not app.exception
    assert "Trò chuyện với cố vấn" in "\n".join(item.value for item in app.markdown)
    assert "Tóm tắt dự án" in "\n".join(item.value for item in app.markdown)
    assert "Tiến độ giai đoạn" in "\n".join(item.value for item in app.markdown)
    assert any("Chủ đề & khoảng trống" in button.label for button in app.button)
    assert [m.content for m in project.messages] == english_messages
    vi_rendered = "\n".join(item.value for item in app.markdown)
    assert "My exact question?" in vi_rendered and "My exact answer." in vi_rendered
    assert build_messages(system_prompt="prompt", project=project, cfg=cfg) == english_context


def test_language_switch_preserves_stage_progress_value_on_following_rerun(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    app.select_slider(key="current-stage-progress-en").set_value("Halfway").run()
    assert app.session_state.project.stage_progress["topic_gap"] == 50

    app.selectbox(key="ui_language").select("vi").run()
    assert app.select_slider(key="current-stage-progress-vi").value == "Xong một nửa"
    assert app.session_state.project.stage_progress["topic_gap"] == 50
    app.selectbox(key="llm-provider-vi").select("Claude Haiku 5.5 (chưa có key)").run()
    assert app.select_slider(key="current-stage-progress-vi").value == "Xong một nửa"
    assert app.session_state.project.stage_progress["topic_gap"] == 50


def test_language_switch_preserves_provider_selection(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    app.selectbox(key="llm-provider-en").select("Claude Haiku 5.5 (no key)").run()
    assert app.session_state["_llm_provider_canonical"] == "anthropic"

    app.selectbox(key="ui_language").select("vi").run()
    assert app.session_state.llm_provider == "anthropic"
    app.button(key="header-cta").click().run()
    assert app.session_state.llm_provider == "anthropic"


def test_language_switch_preserves_academic_level_selection(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    app.button(key="header-cta").click().run()
    app.text_input(key="details-name").set_value("Plant study")
    app.text_input(key="details-field").set_value("Biology")
    app.text_area(key="details-topic").set_value("Plant growth")
    app.selectbox(key="details-level-en").select("Master's")
    app.button(key="FormSubmitter:project-details-form-Save").click().run()
    assert app.session_state.project.details.level == "masters"

    app.button(key="header-cta").click().run()
    app.selectbox(key="ui_language").select("vi").run()
    assert app.session_state["details-level-vi"] == "Thạc sĩ"
    app.button(key="FormSubmitter:project-details-form-Lưu").click().run()
    assert app.session_state.project.details.level == "masters"


def test_existing_error_banner_renders_in_selected_language(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    app.session_state["chat_error"] = {"key": "error.rate_limit", "params": {}, "retryable": True}
    app.selectbox(key="ui_language").select("vi").run()
    assert any("Dịch vụ cố vấn đang bận" in item.value for item in app.error)


def test_project_form_validation_save_and_cancel(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch, key_present=True)
    app.button(key="header-cta").click().run()
    assert any(item.key == "details-topic" for item in app.text_area)
    app.button(key="FormSubmitter:project-details-form-Save").click().run()
    assert app.session_state["editing_details"]
    assert len(app.error) == 1
    assert any("Enter a value" in item.value for item in app.error)

    app.text_input(key="details-name").set_value("Plant study")
    app.text_input(key="details-field").set_value("Biology")
    app.text_area(key="details-topic").set_value("Plant growth")
    app.selectbox(key="details-level-en").select("Master's")
    app.button(key="FormSubmitter:project-details-form-Save").click().run()
    assert not app.session_state["editing_details"]
    assert app.session_state.project.name == "Plant study"
    assert app.session_state.project.details.field == "Biology"
    context = build_messages(
        system_prompt="prompt",
        project=app.session_state.project,
        cfg=load_config(Path(__file__).resolve().parents[1] / "config.toml"),
    )[0]["content"]
    assert "Field: Biology" in context and "Topic: Plant growth" in context and "Level: Master's" in context
    assert "Plant study" in "\n".join(item.value for item in app.markdown)

    app.button(key="header-cta").click().run()
    app.text_input(key="details-name").set_value("Discard me")
    app.button(key="FormSubmitter:project-details-form-Cancel").click().run()
    assert app.session_state.project.name == "Plant study"
    assert not app.session_state["editing_details"]


def test_progress_slider_updates_ring_and_next_stage(tmp_path, monkeypatch):
    app = setup_app(tmp_path, monkeypatch)
    app.select_slider(key="current-stage-progress-en").set_value("Halfway").run()
    assert app.session_state.project.stage_progress["topic_gap"] == 50
    assert 'class="mentor-ring-label">6%' in "\n".join(item.value for item in app.markdown)
    app.select_slider(key="current-stage-progress-en").set_value("Done").run()
    app.button(key="next-stage").click().run()
    assert app.session_state.project.current_stage_id == "research_questions"
    assert app.select_slider(key="current-stage-progress-en").value == "Not started"
