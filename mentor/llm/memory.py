"""Rolling project memory that keeps each model request within context limits."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

from mentor.config import AppConfig
from mentor.llm.client import LLMResponseError
from mentor.models import LEVELS, Message, Project
from mentor.stages import stage_by_id
from mentor.storage.paths import atomic_write_text, project_dir


class CompleteClient(Protocol):
    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        """Return one complete model response."""
        ...


class MemoryWriteError(Exception):
    """Raised when the safe memory file cannot be saved."""


def needs_reset(project: Project, cfg: AppConfig) -> bool:
    """Tell whether the project has reached its memory refresh interval."""
    return project.requests_since_reset >= cfg.memory.reset_every_requests


def register_request(project: Project, content: str, stage_id: str | None = None) -> Message:
    """Append a student message and count it toward the refresh interval."""
    message = Message("user", content, stage_id or project.current_stage_id)
    project.messages.append(message)
    project.requests_since_reset += 1
    return message


def _session_text(project: Project, max_chars: int = 24000) -> str:
    pieces: list[str] = []
    for message in project.messages[project.context_start_index :]:
        if message.role not in {"user", "assistant"}:
            continue
        label = "Student" if message.role == "user" else "Mentor"
        pieces.append(f"{label}: {message.content[:2000]}")
    kept: list[str] = []
    total = 0
    for piece in reversed(pieces):
        addition = len(piece) + (1 if kept else 0)
        if total + addition > max_chars:
            break
        kept.append(piece)
        total += addition
    return "\n".join(reversed(kept))


def summarise(client: CompleteClient, project: Project, cfg: AppConfig) -> str:
    """Ask for a factual, compact memory using only the current project data."""
    stage = stage_by_id(project.current_stage_id)
    details = project.details
    information = [
        f"Previous memory:\n{project.memory_summary or 'unknown'}",
        "Project details:",
        f"Topic: {details.topic or 'unknown'}",
        f"Field: {details.field or 'unknown'}",
        f"Level: {LEVELS.get(details.level, 'unknown')}",
        f"Target journal: {details.target_journal or 'unknown'}",
        f"Deadline: {details.deadline.isoformat() if details.deadline else 'unknown'}",
        f"Current stage: {stage.number} of 8 — {stage.title}. {stage.summary}",
    ]
    header = "\n".join(information)
    session_prefix = "\nSession messages:\n"
    # Keep project facts intact; spend only the remaining prompt budget on recent chat.
    session = _session_text(project, max(0, 24000 - len(header) - len(session_prefix)))
    user_content = header + session_prefix + (session or "unknown")
    prompt = (
        "Write a compact project memory under "
        f"{cfg.memory.summary_max_words} words. Use these headings: Topic, Field, Level, Target journal, "
        "Current stage, Decisions made, Open questions, Key feedback. Use only what's in the input; write "
        "'unknown' when missing; include no invented sources. "
        "Write the memory in English, even if the conversation is in another language."
    )
    result = client.complete(
        [{"role": "system", "content": prompt}, {"role": "user", "content": user_content}],
        temperature=0.2,
        max_tokens=cfg.memory.summary_max_words * 2 + 100,
    ).strip()
    if not result:
        raise LLMResponseError()
    words = result.split()
    if len(words) > cfg.memory.summary_max_words:
        result = " ".join(words[: cfg.memory.summary_max_words]) + " …"
    return result


def memory_markdown(project_name: str, summary: str, updated_at: str) -> str:
    """Format the saved project memory as Markdown."""
    return f"# Project memory — {project_name}\n\n_Updated: {updated_at}_\n\n{summary}\n"


def reset_notice_text() -> str:
    """Describe which context was carried into a refreshed session."""
    return (
        "Context refreshed to keep replies fast. Carried over: your project details, current stage, and "
        "a summary of our work so far (decisions, open questions, key feedback). Your full chat history "
        "is still saved here."
    )


def refresh_memory(
    client: CompleteClient,
    project: Project,
    cfg: AppConfig,
    *,
    now: datetime | None = None,
) -> str:
    """Write a fresh summary, then atomically move the project to a new session."""
    summary = summarise(client, project, cfg)
    timestamp = (now or datetime.now(UTC)).astimezone(UTC).isoformat()
    path = project_dir(cfg, project.name) / "memory.md"
    try:
        atomic_write_text(path, memory_markdown(project.name, summary, timestamp))
    except OSError:
        # Keep the OS path and details out of the student-facing error chain.
        raise MemoryWriteError(f"Could not save project memory to {path}.") from None

    # Persist the memory before changing the in-memory project state.
    project.memory_summary = summary
    project.memory_updated_at = timestamp
    project.messages.append(Message("notice", reset_notice_text(), project.current_stage_id))
    project.context_start_index = len(project.messages)
    project.requests_since_reset = 0
    return summary
