import os
from pathlib import Path

from test_chat import FakeClient, make_app

from mentor.config import load_config
from mentor.ui.live_editor import _status
from mentor.writing.live import LiveSession, handle_live_event


def test_live_editor_renders_by_default_when_enabled_without_calling_model(tmp_path, monkeypatch):
    client = FakeClient()
    app = make_app(tmp_path, monkeypatch, client, assistant_live=None)
    assert not app.exception
    assert client.json_calls == []
    assert any("Spelling is checked on this device" in caption.value for caption in app.caption)
    app.run()
    assert client.json_calls == []


def test_live_toggle_is_translated_and_stage_five_textarea_remains_available(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    app.session_state["ui_language"] = "vi"
    app.run()
    assert any(toggle.label == "Kiểm tra trực tiếp" for toggle in app.toggle)
    app.toggle(key="assistant-live-vi").set_value(True).run()
    assert not app.exception
    assert any("Chính tả được kiểm tra" in caption.value for caption in app.caption)


def test_live_pause_status_renders_in_panel(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, FakeClient())
    app.session_state["assistant_live"] = True
    app.session_state["assistant-text"] = "A sentence to check."
    app.session_state["live_error"] = "live.error.parse"
    app.session_state["live_scope"] = "deepseek:deepseek-flash"
    app.session_state["live_text_rev"] = app.session_state.get("assistant_text_rev", 0)
    app.run()
    assert not app.exception
    cfg = load_config(Path(os.environ["MENTOR_CONFIG"]))
    assert _status([], app.session_state["assistant-text"], cfg, app.session_state).startswith(
        "Grammar check paused")
    assert "live-status-copy" not in app.session_state


def test_live_event_handler_result_is_rendered_in_the_assistant_panel(tmp_path, monkeypatch):
    client = FakeClient()
    client.json_reply = "not valid JSON"
    app = make_app(tmp_path, monkeypatch, client, assistant_live=True)
    text = "A complete sentence to proofread."
    state = LiveSession(text=text)
    handle_live_event(
        {"type": "check", "seq": 1, "text": text}, state, client_factory=lambda: client,
        cfg=load_config(Path(os.environ["MENTOR_CONFIG"])), scope="deepseek:deepseek-flash",
        project=app.session_state.project, chat_pending=False,
    )
    app.session_state["assistant-text"] = state.text
    app.session_state["live_cache"] = state.cache
    app.session_state["live_ignored"] = state.ignored
    app.session_state["live_ignored_words"] = state.ignored_words
    app.session_state["live_last_seq"] = state.last_seq
    app.session_state["live_more_pending"] = state.more_pending
    app.session_state["live_error"] = state.error_key
    app.session_state["live_status"] = state.status
    app.session_state["live_scope"] = "deepseek:deepseek-flash"
    app.session_state["live_text_rev"] = app.session_state.get("assistant_text_rev", 0)
    app.run()
    assert not app.exception
    cfg = load_config(Path(os.environ["MENTOR_CONFIG"]))
    assert _status([], text, cfg, app.session_state).startswith("Grammar check paused")


def test_live_without_key_stays_local_and_shows_spelling_only(tmp_path, monkeypatch):
    client = FakeClient()
    app = make_app(tmp_path, monkeypatch, client)
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    app.session_state["assistant_live"] = True
    app.session_state["assistant-text"] = "A complete paragraph for spelling."
    app.run()
    assert not app.exception
    cfg = load_config(Path(os.environ["MENTOR_CONFIG"]))
    assert app.session_state.get("live_status") is None
    assert "Spelling only" in _status([], app.session_state["assistant-text"], cfg, app.session_state)
    assert client.json_calls == []
