from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from mentor.llm.client import LLMError
from mentor.models import Message
from mentor.ui.chat import GuardedStream, _finalize


class FakeClient:
    def __init__(self, scripts: list[list[str | Exception]] | None = None):
        self.scripts = scripts or []
        self.messages: list[list[dict[str, str]]] = []
        self.complete_error: Exception | None = None
        self.json_calls = []
        self.json_reply = '{"items":[]}'

    def stream_chat(self, messages: list[dict[str, str]]) -> Iterator[str]:
        self.messages.append(messages)
        script = self.scripts.pop(0)
        for item in script:
            if isinstance(item, Exception):
                raise item
            yield item

    def complete(self, messages: list[dict[str, str]], **kwargs: object) -> str:
        if self.complete_error:
            raise self.complete_error
        return "A compact research summary."

    def complete_json(self, messages, *, schema, max_tokens):
        self.json_calls.append((messages, schema, max_tokens))
        return self.json_reply


def make_app(
    tmp_path: Path, monkeypatch, client: FakeClient | None = None, *, assistant_live: bool | None = False
) -> AppTest:
    root = Path(__file__).resolve().parents[1]
    content = (root / "config.toml").read_text(encoding="utf-8")
    content = content.replace('projects_dir = "projects"', f'projects_dir = "{tmp_path / "projects"}"')
    content = content.replace("reset_every_requests = 15", "reset_every_requests = 2")
    config_path = tmp_path / "config.toml"
    config_path.write_text(content, encoding="utf-8")
    (tmp_path / "system_prompt.txt").write_text(
        (root / "system_prompt.txt").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setenv("MENTOR_CONFIG", str(config_path))
    monkeypatch.setenv("MENTOR_SKIP_DOTENV", "1")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-secret")
    app = AppTest.from_file(root / "app.py")
    if assistant_live is not None:
        app.session_state["assistant_live"] = assistant_live
    if client:
        app.session_state["chat_client"] = client
    app.run()
    return app


def text_values(app: AppTest) -> str:
    values: list[str] = []
    for name in ("markdown", "error", "warning", "caption"):
        values.extend(item.value for item in getattr(app, name))
    return "\n".join(values)


def send(app: AppTest, value: str) -> AppTest:
    app.chat_input[0].set_value(value).run()
    return app


def test_send_streams_reply_and_uses_system_message_first(tmp_path, monkeypatch) -> None:
    client = FakeClient([["A clear ", "answer."]])
    app = make_app(tmp_path, monkeypatch, client)
    send(app, "  How should I frame my question?  ")

    assert not app.exception
    assert "How should I frame my question?" in text_values(app)
    assert "A clear answer." in text_values(app)
    assert any("1 / 2 requests" in item.value for item in app.markdown)
    assert client.messages[0][0]["role"] == "system"
    system_content = client.messages[0][0]["content"].lower()
    assert "mentor" in system_content or "research" in system_content


def test_retryable_error_can_retry_without_duplicate_request(tmp_path, monkeypatch) -> None:
    client = FakeClient([[LLMError("error.generic", retryable=True)], ["Recovered reply."]])
    app = make_app(tmp_path, monkeypatch, client)
    send(app, "Try this")
    assert any("mentor service could not complete" in item.value for item in app.error)
    assert [button.label for button in app.button if button.key == "chat-retry"] == ["Retry"]

    app.button(key="chat-retry").click().run()
    values = text_values(app)
    assert "Recovered reply." in values
    assert values.count("Try this") == 1
    assert app.session_state.project.requests_since_reset == 1
    assert len([message for message in app.session_state.project.messages if message.role == "user"]) == 1


def test_non_retryable_error_has_no_retry_button(tmp_path, monkeypatch) -> None:
    client = FakeClient([[LLMError("error.generic")]])
    app = make_app(tmp_path, monkeypatch, client)
    send(app, "Bad request")
    assert any("mentor service could not complete" in item.value for item in app.error)
    assert not any(button.key == "chat-retry" for button in app.button)


def test_mid_stream_error_keeps_partial_reply_without_retry(tmp_path, monkeypatch) -> None:
    client = FakeClient([["Some useful text", LLMError("error.generic", retryable=True)]])
    app = make_app(tmp_path, monkeypatch, client)
    send(app, "Continue")
    assert "Some useful text" in text_values(app)
    assert "reply interrupted" in text_values(app)
    assert any("mentor service could not complete" in item.value for item in app.error)
    assert not any(button.key == "chat-retry" for button in app.button)


def test_reset_writes_memory_and_adds_notice(tmp_path, monkeypatch) -> None:
    client = FakeClient([["one"], ["two"], ["three"]])
    app = make_app(tmp_path, monkeypatch, client)
    send(app, "first")
    send(app, "second")
    send(app, "third")
    project = app.session_state.project

    assert "Context refreshed to keep replies fast." in text_values(app)
    saved = list((tmp_path / "projects").glob("local/*/memory.md"))
    assert len(saved) == 1
    assert "A compact research summary." in saved[0].read_text(encoding="utf-8")
    assert project.requests_since_reset == 1
    assert any("1 / 2 requests" in item.value for item in app.markdown)
    assert len(client.messages) == 3


def test_reset_failure_warns_but_still_sends(tmp_path, monkeypatch) -> None:
    client = FakeClient([["one"], ["two"], ["three"]])
    client.complete_error = LLMError("error.generic")
    app = make_app(tmp_path, monkeypatch, client)
    send(app, "first")
    send(app, "second")
    send(app, "third")
    assert any("Couldn't refresh the context summary" in item.value for item in app.warning)
    assert "three" in text_values(app)
    assert app.session_state.project.requests_since_reset == 3


def test_missing_key_disables_input_without_calling_fake(tmp_path, monkeypatch) -> None:
    client = FakeClient([["should not run"]])
    app = make_app(tmp_path, monkeypatch, client)
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    app.run()
    assert app.chat_input[0].disabled
    assert "Add <code>DEEPSEEK_API_KEY</code>" in text_values(app)
    assert client.messages == []
    assert "sk-test-secret" not in text_values(app)


def test_secret_never_appears_in_rendered_values(tmp_path, monkeypatch) -> None:
    app = make_app(tmp_path, monkeypatch, FakeClient([["reply"]]))
    send(app, "question")
    assert "sk-test-secret" not in text_values(app)


def test_raw_html_message_uses_safe_markdown(tmp_path, monkeypatch) -> None:
    app = make_app(tmp_path, monkeypatch)
    app.session_state.project.messages.append(
        Message("user", "<b>x</b><script>alert(1)</script>", "topic_gap")
    )
    calls = []
    import mentor.ui.chat as chat

    original_markdown = chat.st.markdown

    def capture_markdown(body: str, *args: object, **kwargs: object):
        if "<script>" in body:
            calls.append(kwargs)
        return original_markdown(body, *args, **kwargs)

    monkeypatch.setattr(chat.st, "markdown", capture_markdown)
    app.run()
    assert calls and all(call.get("unsafe_allow_html") is not True for call in calls)


def test_guarded_stream_keeps_chunks_and_midstream_error() -> None:
    guarded = GuardedStream(iter(["first", " second"]))
    assert list(guarded) == ["first", " second"]
    assert guarded.text == "first second"
    assert guarded.error is None

    def partial_then_error() -> Iterator[str]:
        yield "partial"
        raise LLMError("error.generic")

    guarded = GuardedStream(partial_then_error())
    assert list(guarded) == ["partial"]
    assert guarded.text == "partial"
    assert guarded.error is not None
    assert guarded.error.user_message == "The mentor service could not complete this request."


def test_app_owned_client_is_rebuilt_after_credential_revision(tmp_path, monkeypatch) -> None:
    import mentor.ui.chat as chat
    from mentor.config import load_config

    cfg = load_config(Path(__file__).resolve().parents[1] / "config.toml")

    class State(dict):
        __getattr__ = dict.__getitem__

        def __setattr__(self, key, value):
            self[key] = value

    state = State(chat_error={"message": "stale auth", "retryable": False})
    monkeypatch.setattr(chat.st, "session_state", state)
    revision = [1]
    monkeypatch.setattr(chat, "credential_revision", lambda: revision[0])
    clients = [FakeClient(), FakeClient()]
    monkeypatch.setattr(chat, "make_client", lambda *_: clients.pop(0))

    first = chat._get_client(cfg)
    assert first is not None
    assert state["chat_client_owned"] is True
    assert state["chat_client_rev"] == 1
    revision[0] = 2
    second = chat._get_client(cfg)
    assert second is not first
    assert state["chat_client_rev"] == 2
    assert state["chat_error"] is None


def test_injected_client_survives_credential_revision_change(monkeypatch) -> None:
    import mentor.ui.chat as chat
    from mentor.config import load_config

    cfg = load_config(Path(__file__).resolve().parents[1] / "config.toml")

    injected = FakeClient()

    class State(dict):
        __getattr__ = dict.__getitem__

        def __setattr__(self, key, value):
            self[key] = value

    state = State(chat_client=injected)
    monkeypatch.setattr(chat.st, "session_state", state)
    monkeypatch.setattr(chat, "credential_revision", lambda: 10)
    monkeypatch.setattr(chat, "make_client", lambda *_: pytest.fail("injected client was dropped"))

    assert chat._get_client(cfg) is injected


def test_guarded_stream_error_before_text() -> None:
    def error_before_text() -> Iterator[str]:
        raise LLMError("error.generic")
        yield "unused"

    guarded = GuardedStream(error_before_text())
    assert list(guarded) == []
    assert guarded.text == ""
    assert guarded.error is not None
    assert guarded.error.user_message == "The mentor service could not complete this request."


def test_finalize_complete_reply() -> None:
    from mentor.models import Project

    project = Project.new("Test")
    stream = GuardedStream(iter(["answer"]))
    assert list(stream) == ["answer"]
    error = _finalize(project, stream, interrupted=False)
    assert error is None
    assert [(message.role, message.content) for message in project.messages] == [("assistant", "answer")]


def test_finalize_partial_error_and_interruption() -> None:
    from mentor.models import Project

    project = Project.new("Test")
    guarded = GuardedStream(iter(()))
    guarded.parts.append("partial")
    guarded.error = LLMError("error.generic")
    error = _finalize(project, guarded, interrupted=False)
    assert project.messages[-1].content == "partial\n\n_(reply interrupted)_"
    assert error == {"key": "error.generic", "params": {}, "retryable": False}

    project = Project.new("Test")
    guarded = GuardedStream(iter(()))
    guarded.parts.append("partial")
    error = _finalize(project, guarded, interrupted=True)
    assert project.messages[-1].content == "partial\n\n_(reply interrupted)_"
    assert error == {"key": "error.interrupted", "params": {}, "retryable": False}


def test_finalize_empty_error_and_interrupted_before_start() -> None:
    from mentor.models import Project

    project = Project.new("Test")
    error = _finalize(project, GuardedStream(iter(())), interrupted=False)
    assert project.messages == []
    assert error is None

    guarded = GuardedStream(iter(()))
    guarded.error = LLMError("error.generic", retryable=True)
    error = _finalize(project, guarded, interrupted=False)
    assert project.messages == []
    assert error == {"key": "error.generic", "params": {}, "retryable": True}

    project.messages.append(Message("user", "question", project.current_stage_id))
    error = _finalize(project, None, interrupted=True)
    assert project.messages[-1].role == "user"
    assert error == {"key": "error.interrupted_before", "params": {}, "retryable": True}


def test_guarded_stream_closes_inner_iterator_on_early_close() -> None:
    closed = []

    def chunks() -> Iterator[str]:
        try:
            yield "partial"
            yield "later"
        finally:
            closed.append(True)

    iterator = iter(GuardedStream(chunks()))
    assert next(iterator) == "partial"
    iterator.close()
    assert closed == [True]


def test_interrupted_started_send_finalizes_partial_and_preserves_counter(tmp_path, monkeypatch) -> None:
    app = make_app(tmp_path, monkeypatch)
    project = app.session_state.project
    project.requests_since_reset = 1
    project.messages.append(Message("user", "question", project.current_stage_id))
    stream = GuardedStream(iter(()))
    stream.parts.append("some partial text")
    app.session_state["chat_pending"] = {
        "text": "question",
        "started": True,
        "registered": True,
        "stream": stream,
    }
    app.run()
    values = text_values(app)
    assert "some partial text" in values
    assert "reply interrupted" in values
    assert app.session_state["chat_pending"] is None
    assert project.requests_since_reset == 1


def test_interrupted_started_send_before_stream_shows_retry(tmp_path, monkeypatch) -> None:
    app = make_app(tmp_path, monkeypatch)
    project = app.session_state.project
    project.messages.append(Message("user", "question", project.current_stage_id))
    app.session_state["chat_pending"] = {
        "text": "question",
        "started": True,
        "registered": True,
        "stream": None,
    }
    app.run()
    assert any("interrupted before it started" in item.value for item in app.error)
    assert any(button.key == "chat-retry" for button in app.button)
    assert app.session_state["chat_pending"] is None


def test_unregistered_started_send_resumes_and_registers_once(tmp_path, monkeypatch) -> None:
    client = FakeClient([["answer"]])
    app = make_app(tmp_path, monkeypatch, client)
    app.session_state["chat_pending"] = {
        "text": "question",
        "started": True,
        "registered": False,
        "stream": None,
    }

    app.run()

    project = app.session_state.project
    assert not app.exception
    assert [message.content for message in project.messages if message.role == "user"] == ["question"]
    assert [message.content for message in project.messages if message.role == "assistant"] == ["answer"]
    assert project.requests_since_reset == 1
    assert app.session_state["chat_pending"] is None


def test_finalized_reply_with_no_pending_send_is_not_duplicated(tmp_path, monkeypatch) -> None:
    app = make_app(tmp_path, monkeypatch)
    project = app.session_state.project
    project.messages.extend(
        [
            Message("user", "question", project.current_stage_id),
            Message("assistant", "answer", project.current_stage_id),
        ]
    )
    app.session_state["chat_pending"] = None

    app.run()

    assert [message.content for message in project.messages if message.role == "assistant"] == ["answer"]


def test_retry_hidden_when_key_is_removed(tmp_path, monkeypatch) -> None:
    client = FakeClient([[LLMError("error.generic", retryable=True)]])
    app = make_app(tmp_path, monkeypatch, client)
    send(app, "question")
    assert any(button.key == "chat-retry" for button in app.button)
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    app.run()
    assert not any(button.key == "chat-retry" for button in app.button)
    assert app.chat_input[0].disabled


def test_pending_is_cleared_before_finalize_on_both_paths(tmp_path, monkeypatch) -> None:
    import streamlit as st

    import mentor.ui.chat as chat

    seen: list[object] = []
    real_finalize = chat._finalize

    def spy(*args, **kwargs):
        # A rerun after _finalize appends must not find the pending send again.
        seen.append(st.session_state.get("chat_pending"))
        return real_finalize(*args, **kwargs)

    monkeypatch.setattr(chat, "_finalize", spy)
    app = make_app(tmp_path, monkeypatch, FakeClient([["A reply."]]))
    send(app, "question")
    project = app.session_state.project
    stream = GuardedStream(iter(()))
    stream.parts.append("partial")
    app.session_state["chat_pending"] = {
        "text": None,
        "started": True,
        "registered": True,
        "stream": stream,
    }
    app.run()
    assert not app.exception
    assert seen == [None, None]
    assert [m.role for m in project.messages].count("assistant") == 2


def test_unanswered_question_without_error_state_still_offers_retry(tmp_path, monkeypatch) -> None:
    client = FakeClient([["Recovered reply."]])
    app = make_app(tmp_path, monkeypatch, client)
    project = app.session_state.project
    project.messages.append(Message("user", "lost question", project.current_stage_id))
    project.requests_since_reset = 1
    app.session_state["chat_error"] = None
    app.run()
    app.button(key="chat-retry").click().run()
    assert not app.exception
    assert [m.role for m in project.messages] == ["user", "assistant"]
    assert project.requests_since_reset == 1
