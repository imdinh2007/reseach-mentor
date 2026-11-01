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

    state = State(
        {
            "chat_pending": None,
            "chat_system_prompt": app.session_state["chat_system_prompt"],
            "llm_provider": "deepseek",
        }
    )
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
    assert all(
        "Selected draft excerpt" not in message.content for message in app.session_state.project.messages
    )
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


def test_isolated_strict_review_uses_only_system_and_selected_excerpt(tmp_path, monkeypatch):
    client = FakeClient([["Review result."]])
    app = make_app(tmp_path, monkeypatch, client)
    app.session_state.project.messages.append(
        __import__("mentor.models", fromlist=["Message"]).Message(
            "user", "Earlier project question", app.session_state.project.current_stage_id
        )
    )
    app.session_state.chat_pending = {
        "text": "Strict review marker",
        "started": False,
        "registered": False,
        "stream": None,
        "model_text": "Fixed instruction\n<<<\nOnly selected text\n>>>",
        "isolated": True,
    }
    app.session_state.project.current_stage_id = "revision"
    app.run()
    assert len(client.messages) == 1
    sent = client.messages[0]
    assert [item["role"] for item in sent] == ["system", "user"]
    assert sent[-1]["content"] == "Fixed instruction\n<<<\nOnly selected text\n>>>"
    assert all("Earlier project question" not in item["content"] for item in sent)


def test_feedback_refreshes_memory_at_boundary_but_strict_review_does_not(tmp_path, monkeypatch):
    from test_chat import make_app

    ordinary_client = FakeClient([["Feedback reply."]])
    ordinary_complete = []
    original_complete = ordinary_client.complete

    def track_complete(*args, **kwargs):
        ordinary_complete.append(args[0])
        return original_complete(*args, **kwargs)

    ordinary_client.complete = track_complete
    ordinary_root = tmp_path / "ordinary"
    ordinary_root.mkdir()
    ordinary = make_app(ordinary_root, monkeypatch, ordinary_client)
    ordinary.session_state.project.requests_since_reset = 2  # test config refreshes every 2 requests
    ordinary.session_state.chat_pending = {
        "text": "Per-part feedback",
        "started": False,
        "registered": False,
        "stream": None,
        "model_text": "Feedback instruction\n<<<\nSelected part\n>>>",
        "isolated": False,
    }
    ordinary.run()
    assert len(ordinary_complete) == 1
    assert len(ordinary_client.messages) == 1
    assert ordinary.session_state.project.requests_since_reset == 1

    strict_client = FakeClient([["Strict review reply."]])
    strict_complete = []
    original_strict_complete = strict_client.complete

    def track_strict_complete(*args, **kwargs):
        strict_complete.append(args[0])
        return original_strict_complete(*args, **kwargs)

    strict_client.complete = track_strict_complete
    strict_root = tmp_path / "strict"
    strict_root.mkdir()
    strict = make_app(strict_root, monkeypatch, strict_client)
    strict.session_state.project.requests_since_reset = 2
    strict.session_state.chat_pending = {
        "text": "Strict review",
        "started": False,
        "registered": False,
        "stream": None,
        "model_text": "Fixed instruction\n<<<\nSelected part\n>>>",
        "isolated": True,
    }
    strict.run()
    assert strict_complete == []
    assert len(strict_client.messages) == 1
    assert strict.session_state.project.requests_since_reset == 3


def test_strict_review_button_and_retry_send_only_selected_part(tmp_path, monkeypatch):
    client = FakeClient(
        [[LLMError("error.generic", retryable=True)], ["Recovered strict review."]]
    )
    app = make_app(tmp_path, monkeypatch, client)
    app.session_state.project.current_stage_id = "revision"
    app.session_state["draft"] = {
        "filename": "strict.txt",
        "kind": "txt",
        "text": "FIRST_PART_SENTINEL " + ("earlier text " * 460) + "\n\nSELECTED_PART_SENTINEL",
        "char_count": 5000,
        "word_count": 4,
        "truncated": False,
        "page_limited": False,
        "sha256": "strict-fixture",
    }
    app.session_state["draft_part"] = 2
    app.run()
    app.button(key="sw7-strict-review").click().run()
    assert len(client.messages) == 1
    request = client.messages[0]
    assert [message["role"] for message in request] == ["system", "user"]
    prompt = request[-1]["content"]
    assert "SELECTED_PART_SENTINEL" in prompt
    assert "FIRST_PART_SENTINEL" not in prompt
    excerpt = prompt.split("<<<\n", 1)[1].split("\n>>>", 1)[0]
    from mentor.config import load_config

    limit = load_config(tmp_path / "config.toml").upload.feedback_part_chars
    instruction = prompt.split("\n\n<<<\n", 1)[0]
    assert len(excerpt) <= limit
    assert len(prompt) <= len(instruction) + limit + len("\n\n<<<\n\n>>>")
    app.button(key="chat-retry").click().run()
    assert len(client.messages) == 2
    assert client.messages[1][-1]["content"] == prompt
    assert "FIRST_PART_SENTINEL" not in client.messages[1][-1]["content"]
