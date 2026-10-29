from test_chat import FakeClient, make_app

import mentor.ui.chat as chat
from mentor.config import ConfigError, load_config
from mentor.llm.client import LLMError
from mentor.ui.chat import queue_draft_feedback


def test_excerpt_is_sent_once_and_retry_reuses_only_exact_attachment(tmp_path, monkeypatch):
    client = FakeClient([[LLMError("error.generic", retryable=True)], ["Recovered."], ["Typed reply."]])
    app = make_app(tmp_path, monkeypatch, client)
    display = "📎 Feedback request: paper.txt — part 1 of 1 (paragraphs 1–1, 25 characters)"
    model = display + "\nPlease review.\n\n<<<\nSelected draft excerpt\n>>>"
    class State(dict):
        __getattr__ = dict.__getitem__

        def __setattr__(self, key, value):
            self[key] = value

    state = State({
        "chat_pending": None, "chat_system_prompt": app.session_state["chat_system_prompt"],
        "llm_provider": "deepseek",
    })
    config = load_config(tmp_path / "config.toml")
    with monkeypatch.context() as patcher:
        patcher.setattr(chat.st, "session_state", state)
        assert queue_draft_feedback(config, display, model)
    app.session_state["chat_pending"] = state["chat_pending"]
    app.run()
    assert app.session_state.project.messages[-1].content == display
    assert client.messages[0][-1]["content"] == model
    assert "Selected draft excerpt" in client.messages[0][-1]["content"]

    app.button(key="chat-retry").click().run()
    assert client.messages[1][-1]["content"] == model
    assert app.session_state.project.requests_since_reset == 1
    assert len([message for message in app.session_state.project.messages if message.role == "user"]) == 1
    assert app.session_state.get("chat_attachment") is None

    app.chat_input[0].set_value("A normal follow-up").run()
    assert "Selected draft excerpt" not in client.messages[2][-1]["content"]
    assert client.messages[2][-1]["content"] == "A normal follow-up"
    assert any(
        message.role == "user" and message.content == display
        for message in app.session_state.project.messages
    )
    assert all("Selected draft excerpt" not in message.content
               for message in app.session_state.project.messages)
    assert app.session_state.project.requests_since_reset == 2


def test_queue_feedback_noops_for_pending_missing_key_and_prompt_failure(monkeypatch):
    config = load_config()

    class State(dict):
        __getattr__ = dict.__getitem__

        def __setattr__(self, key, value):
            self[key] = value

    state = State({"chat_pending": {"started": False}})
    monkeypatch.setattr(chat.st, "session_state", state)
    assert not queue_draft_feedback(config, "marker", "excerpt")

    state["chat_pending"] = None
    monkeypatch.setattr(chat, "has_api_key", lambda *_: False)
    assert not queue_draft_feedback(config, "marker", "excerpt")

    monkeypatch.setattr(chat, "has_api_key", lambda *_: True)
    monkeypatch.setattr(chat, "load_system_prompt", lambda *_: (_ for _ in ()).throw(ConfigError("bad")))
    assert not queue_draft_feedback(config, "marker", "excerpt")

    state["chat_system_prompt"] = "Cached system prompt"
    assert queue_draft_feedback(config, "marker", "excerpt")
    assert state["chat_pending"]["model_text"] == "excerpt"
