from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from mentor.config import load_config
from mentor.llm.client import LLMResponseError
from mentor.llm.memory import (
    MemoryWriteError,
    needs_reset,
    refresh_memory,
    register_request,
    summarise,
)
from mentor.models import Message, Project, ProjectDetails


class FakeClient:
    def __init__(self, answer: str):
        self.answer = answer
        self.calls = []

    def complete(self, messages, *, max_tokens=None, temperature=None):
        self.calls.append((messages, max_tokens, temperature))
        return self.answer


def test_reset_boundary_and_request_registration() -> None:
    cfg = load_config()
    cfg = replace(cfg, memory=replace(cfg.memory, reset_every_requests=2))
    project = Project.new("Paper")
    assert not needs_reset(project, cfg)
    first = register_request(project, "first")
    assert first.role == "user" and first.stage_id == project.current_stage_id
    assert project.requests_since_reset == 1
    register_request(project, "second", "outline")
    assert project.messages[-1].stage_id == "outline"
    assert needs_reset(project, cfg)


def test_summarise_prompt_content_word_cap_and_empty_reply() -> None:
    cfg = load_config()
    cfg = replace(cfg, memory=replace(cfg.memory, summary_max_words=4))
    project = Project.new("Paper")
    project.details = ProjectDetails("Physics", "Waves", "phd", "Journal X")
    project.messages = [Message("user", "What about resonance?", "topic_gap")]
    client = FakeClient("one two three four five six")
    result = summarise(client, project, cfg)
    messages, max_tokens, temperature = client.calls[0]
    assert result == "one two three four …"
    assert max_tokens == 108 and temperature == 0.2
    assert "under 4 words" in messages[0]["content"]
    assert (
        "Write the memory in English, even if the conversation is in another language."
        in messages[0]["content"]
    )
    assert "Topic: Waves" in messages[1]["content"]
    assert "Field: Physics" in messages[1]["content"]
    assert "Deadline: unknown" in messages[1]["content"]
    assert "Current stage:" in messages[1]["content"]
    assert "What about resonance?" in messages[1]["content"]
    with pytest.raises(LLMResponseError):
        summarise(FakeClient("  "), project, cfg)


def test_summarise_keeps_project_header_and_newest_session_with_large_history() -> None:
    cfg = load_config()
    project = Project.new("Paper")
    project.memory_summary = "Prior findings " + ("memory " * 500)
    project.details = ProjectDetails("Physics", "Wave motion", "phd", "Journal X", date(2027, 5, 1))
    project.messages = [
        *[Message("user", f"old-session-{index} " + ("old " * 500), "topic_gap") for index in range(20)],
        Message("assistant", "newest kept message", "topic_gap"),
    ]
    client = FakeClient("memory")

    summarise(client, project, cfg)

    user_content = client.calls[0][0][1]["content"]
    assert len(user_content) <= 24000
    assert "Previous memory:\nPrior findings" in user_content
    assert "Topic: Wave motion" in user_content
    assert "Field: Physics" in user_content
    assert "Deadline: 2027-05-01" in user_content
    assert "Current stage:" in user_content
    assert "newest kept message" in user_content
    assert "old-session-0" not in user_content


def test_refresh_writes_then_mutates_project(tmp_path) -> None:
    cfg = load_config()
    cfg = replace(cfg, storage=replace(cfg.storage, projects_dir=tmp_path / "projects"))
    project = Project.new("A paper")
    project.messages.append(Message("user", "history", "topic_gap"))
    project.requests_since_reset = 8
    timestamp = datetime(2026, 10, 30, tzinfo=UTC)

    assert refresh_memory(FakeClient("Useful memory"), project, cfg, now=timestamp) == "Useful memory"
    path = tmp_path / "projects" / "a-paper" / "memory.md"
    assert "# Project memory — A paper" in path.read_text(encoding="utf-8")
    assert project.memory_updated_at == timestamp.isoformat()
    assert project.memory_summary == "Useful memory"
    assert project.messages[-1].role == "notice"
    assert project.context_start_index == len(project.messages)
    assert project.requests_since_reset == 0
    assert len(project.messages) == 2


def test_refresh_failures_leave_project_unchanged(tmp_path, monkeypatch) -> None:
    cfg = load_config()
    cfg = replace(cfg, storage=replace(cfg.storage, projects_dir=tmp_path / "projects"))
    project = Project.new("Paper")
    project.requests_since_reset = 5
    original = project.to_dict()
    with pytest.raises(LLMResponseError):
        refresh_memory(FakeClient(""), project, cfg)
    assert project.to_dict() == original

    def fail_write(path, text):
        raise OSError("private system detail")

    monkeypatch.setattr("mentor.llm.memory.atomic_write_text", fail_write)
    with pytest.raises(MemoryWriteError) as error:
        refresh_memory(FakeClient("memory"), project, cfg)
    assert "private system detail" not in str(error.value)
    assert project.to_dict() == original
