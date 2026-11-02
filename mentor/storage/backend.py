"""Storage protocols shared by local files and hosted databases."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Protocol

from mentor.models import Project

PROJECT_ID_RE = re.compile(r"^[0-9a-f]{32}$")
STATE_NAMES = {"srs_state", "gym_weak", "gym_progress", "prefs", "llm_caches"}
ATTEMPT_FIELDS = {"attempt_id", "ts", "mode", "item_id", "skill", "score", "passed", "issue_kinds", "seconds"}


class StoreError(Exception):
    """A safe storage error whose kind can be translated by the UI."""

    def __init__(self, kind: str, *, used_bytes: int | None = None):
        if kind not in {"unavailable", "too_large", "limit", "not_found", "invalid", "taken_over"}:
            kind = "unavailable"
        self.kind = kind
        self.used_bytes = used_bytes
        super().__init__(kind)


@dataclass(frozen=True)
class ProjectMeta:
    id: str
    name: str
    stage_id: str
    progress: int
    updated_at: str


def validate_owner(owner: str) -> None:
    if (
        not isinstance(owner, str)
        or not owner
        or len(owner) > 254
        or any(ord(char) < 32 or ord(char) == 127 for char in owner)
        or owner != "local"
        and (owner != owner.lower() or "@" not in owner or any(char.isspace() for char in owner))
    ):
        raise StoreError("invalid")


def validate_project_id(project_id: str) -> None:
    if not isinstance(project_id, str) or PROJECT_ID_RE.fullmatch(project_id) is None:
        raise StoreError("invalid")


def valid_attempt(value: object) -> bool:
    """Drop malformed or unexpected practice rows before they reach charts."""
    if not isinstance(value, dict) or set(value) != ATTEMPT_FIELDS:
        return False
    score = value["score"]
    from mentor.gym.modes import attempt_skills_by_mode

    mode_skills = attempt_skills_by_mode()
    return (
        isinstance(value.get("attempt_id"), str)
        and PROJECT_ID_RE.fullmatch(value["attempt_id"]) is not None
        and isinstance(value["ts"], str)
        and _valid_timestamp(value["ts"])
        and isinstance(value["mode"], str)
        and value["mode"] in mode_skills
        and isinstance(value["item_id"], str)
        and isinstance(value["skill"], str)
        and value["skill"] in mode_skills[value["mode"]]
        and (score is None or isinstance(score, int) and not isinstance(score, bool))
        and isinstance(value["passed"], bool)
        and isinstance(value["issue_kinds"], list)
        and all(isinstance(kind, str) for kind in value["issue_kinds"])
        and isinstance(value["seconds"], (int, float))
        and not isinstance(value["seconds"], bool)
    )


def ensure_attempt_id(attempt: dict) -> dict:
    """Give pre-id rows a stable id so retries remain idempotent."""
    value = dict(attempt)
    if not isinstance(value.get("attempt_id"), str) or not value["attempt_id"]:
        canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        value["attempt_id"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
    return value


def _valid_timestamp(value: str) -> bool:
    from datetime import datetime

    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


class ProjectStore(Protocol):
    def list_projects(self, owner: str) -> list[ProjectMeta]: ...
    def load_project(self, owner: str, project_id: str) -> tuple[Project, str]: ...
    def save_project(self, owner: str, project: Project, memory_md: str) -> None: ...
    def delete_project(self, owner: str, project_id: str) -> None: ...


class PracticeStore(Protocol):
    def add_attempt(self, owner: str, attempt: dict) -> None: ...
    def attempts(self, owner: str) -> list[dict]: ...
    def load_state(self, owner: str, name: str) -> dict: ...
    def save_state(self, owner: str, name: str, value: dict) -> None: ...
