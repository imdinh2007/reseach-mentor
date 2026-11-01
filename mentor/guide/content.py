"""Load and validate the static, bilingual Guide without importing Streamlit."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from mentor.gym.modes import GYM_MODES
from mentor.methods.modes import METHOD_MODES
from mentor.stages import STAGE_IDS

# Kept in the same order as MOCK_RENDERERS in mentor/ui/guide.py (a test checks they match).
MOCK_IDS = (
    "sidebar-setup",
    "chat-bubbles",
    "routine",
    "workspace-card",
    "workspace-tabs",
    "source-matrix",
    "lab-modes",
    "word-budget",
    "section-tracker",
    "draft-checks",
    "journal-finder",
    "question-compare",
    "memory-notice",
    "retry-banner",
    "live-underline",
    "live-popover",
    "suggestion-card",
    "draft-parts",
    "strict-review",
    "reference-row",
    "structure-view",
    "template-list",
    "power-result",
    "data-local",
    "survey-lint",
    "coding-segment",
    "planner-list",
    "gym-card",
    "word-card",
    "gap-quiz",
    "weak-words",
    "daily-mix",
    "progress-tiles",
    "focus-chips",
    "cost-badges",
    "cache-hit",
    "privacy-split",
    "session-storage",
    "projects-menu",
    "integrity",
    "key-box",
    "error-states",
    "browser-support",
    "upload-errors",
    "source-status",
)
SECTION_LIMITS = (2, 7)
STEP_LIMITS = (2, 8)
NOTE_LIMITS = (1, 5)
ID_RE = re.compile(r"^[a-z0-9-]+$")


@dataclass(frozen=True)
class Section:
    id: str
    title: dict[str, str]
    example: str
    steps: dict[str, tuple[str, ...]]
    notes: dict[str, tuple[str, ...]]
    cost: str
    try_target: dict[str, Any] | None


@dataclass(frozen=True)
class Topic:
    id: str
    icon: str
    title: dict[str, str]
    lead: dict[str, str]
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Guide:
    topics: tuple[Topic, ...]


class GuideError(ValueError):
    """Invalid or unreadable guide content."""


def validate_guide(raw: dict) -> list[str]:
    # Report every issue at once so an editor can fix one content file in one pass.
    problems: list[str] = []
    topics = raw.get("topics") if isinstance(raw, dict) else None
    if not isinstance(topics, list) or not topics:
        return ["topics must be a non-empty list"]
    topic_ids: set[str] = set()
    section_ids: set[str] = set()

    def text_pair(value, where):
        if not isinstance(value, dict):
            problems.append(f"{where} must contain en and vi")
            return
        for lang in ("en", "vi"):
            if not isinstance(value.get(lang), str) or not value[lang].strip():
                problems.append(f"{where}.{lang} must be non-empty")

    for ti, topic in enumerate(topics):
        if not isinstance(topic, dict):
            problems.append(f"topic {ti} must be an object")
            continue
        tid = topic.get("id")
        if not isinstance(tid, str) or not ID_RE.fullmatch(tid):
            problems.append(f"invalid topic id: {tid}")
        else:
            if tid in topic_ids:
                problems.append(f"duplicate topic id: {tid}")
            topic_ids.add(tid)
        for field in ("title", "lead"):
            text_pair(topic.get(field), f"{tid}.{field}")
        if not isinstance(topic.get("icon"), str) or not topic["icon"].strip():
            problems.append(f"{tid}.icon must be non-empty")
        sections = topic.get("sections")
        low, high = SECTION_LIMITS
        if not isinstance(sections, list) or not low <= len(sections) <= high:
            problems.append(f"{tid}.sections must contain {low}-{high} sections")
            if not isinstance(sections, list):
                continue
        for section in sections:
            if not isinstance(section, dict):
                problems.append(f"{tid} section must be an object")
                continue
            sid = section.get("id")
            if not isinstance(sid, str) or not ID_RE.fullmatch(sid):
                problems.append(f"invalid section id: {sid}")
            else:
                if sid in section_ids:
                    problems.append(f"duplicate section id: {sid}")
                section_ids.add(sid)
            text_pair(section.get("title"), f"{sid}.title")
            for field, (low, high) in (("steps", STEP_LIMITS), ("notes", NOTE_LIMITS)):
                value = section.get(field)
                if not isinstance(value, dict):
                    problems.append(f"{sid}.{field} must have en and vi lists")
                    continue
                for lang in ("en", "vi"):
                    items = value.get(lang)
                    if not isinstance(items, list) or not low <= len(items) <= high:
                        problems.append(f"{sid}.{field}.{lang} must contain {low}-{high} lines")
                        continue
                    for i, item in enumerate(items):
                        if not isinstance(item, str) or not item.strip():
                            problems.append(f"{sid}.{field}.{lang}[{i}] must be non-empty")
                if (
                    isinstance(value.get("en"), list)
                    and isinstance(value.get("vi"), list)
                    and len(value["en"]) != len(value["vi"])
                ):
                    problems.append(f"{sid}.{field} language lists must have equal length")
            if section.get("cost") not in ("free", "call", "chat"):
                problems.append(f"{sid}.cost is invalid")
            if section.get("example") not in MOCK_IDS:
                problems.append(f"{sid}.example is unknown")
            target = section.get("try")
            if target is not None:
                page = target.get("page") if isinstance(target, dict) else None
                if page not in ("mentor", "gym", "progress"):
                    problems.append(f"{sid}.try.page is invalid")
                    continue
                stage, mode = target.get("stage"), target.get("mode")
                if stage is not None and (page != "mentor" or stage not in STAGE_IDS):
                    problems.append(f"{sid}.try.stage is invalid")
                if mode is not None:
                    allowed = (
                        GYM_MODES
                        if page == "gym"
                        else METHOD_MODES
                        if page == "mentor" and stage == "methodology"
                        else ()
                    )
                    if mode not in allowed:
                        problems.append(f"{sid}.try.mode is invalid")
    return problems


@cache
def load_guide(path: str | Path | None = None) -> Guide:
    # The guide is static, so read and validate it once per process and path.
    source = (
        Path(path)
        if path
        else Path(__file__).resolve().parents[2] / "data" / "guide" / "guide.json"
    )
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GuideError(f"Could not read Guide content at {source}: {exc}") from exc
    problems = validate_guide(raw)
    if problems:
        raise GuideError("Invalid Guide content: " + "; ".join(problems))
    return Guide(
        tuple(
            Topic(
                t["id"],
                t["icon"],
                t["title"],
                t["lead"],
                tuple(
                    Section(
                        s["id"],
                        s["title"],
                        s["example"],
                        {k: tuple(v) for k, v in s["steps"].items()},
                        {k: tuple(v) for k, v in s["notes"].items()},
                        s["cost"],
                        s.get("try"),
                    )
                    for s in t["sections"]
                ),
            )
            for t in raw["topics"]
        )
    )


def resolve_topic(requested: str | None, guide: Guide) -> str:
    ids = [topic.id for topic in guide.topics]
    return requested if requested in ids else ids[0]
