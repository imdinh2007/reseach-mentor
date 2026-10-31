"""Cached validation for the hand-written stage workspace content."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from string import Formatter

from mentor.stages import STAGE_IDS

ROOT = Path(__file__).resolve().parents[2] / "data" / "stages"


@cache
def load_workspace() -> dict:
    """Load all eight workspace definitions and reject incomplete translations."""
    value = json.loads((ROOT / "workspace.json").read_text(encoding="utf-8"))
    if not isinstance(value, dict) or set(value) != set(STAGE_IDS):
        raise ValueError("workspace content must define all eight stages")
    seen_rules = {
        "focused_topic_ok",
        "keywords_ready",
        "papers_noted",
        "gap_statement_ok",
        "main_rq_ok",
        "sub_rqs_set",
        "finer_done",
        "hypotheses_set",
    }
    for stage_id, item in value.items():
        if not isinstance(item, dict) or not item.get("goal") or not item.get("goal_vi"):
            raise ValueError(f"invalid workspace content for {stage_id}")
        produce = item.get("produce", [])
        starters = item.get("starters", [])
        if not 3 <= len(produce) <= 5 or len(starters) != 3:
            raise ValueError(f"invalid workspace counts for {stage_id}")
        ids = set()
        for row in produce:
            if not row.get("id") or row["id"] in ids or not row.get("label") or not row.get("label_vi"):
                raise ValueError(f"invalid checklist item for {stage_id}")
            ids.add(row["id"])
            if row.get("auto") and row["auto"] not in seen_rules:
                raise ValueError(f"unknown checklist rule: {row['auto']}")
        for row in starters:
            if (
                not row.get("text")
                or not row.get("text_vi")
                or len(row["text"].split()) > 25
                or len(row["text_vi"].split()) > 25
            ):
                raise ValueError(f"invalid starter question for {stage_id}")
    return value


@cache
def load_gap_types() -> list[dict]:
    """Load the seven original gap-type explanations."""
    items = json.loads((ROOT / "gap_types.json").read_text(encoding="utf-8"))
    if len(items) != 7 or len({item["id"] for item in items}) != 7:
        raise ValueError("gap types must contain seven unique ids")
    for item in items:
        for key in ("title", "definition", "example", "question"):
            if not item.get(key) or not item.get(f"{key}_vi"):
                raise ValueError(f"gap type {item['id']} is missing {key} translation")
    return items


@cache
def load_rq_examples() -> list[dict]:
    """Load the translated, checked example question bank."""
    items = json.loads((ROOT / "rq_examples.json").read_text(encoding="utf-8"))
    if len(items) != 40 or len({item.get("id") for item in items}) != 40:
        raise ValueError("the RQ example bank must contain forty unique examples")
    required = {"question", "question_vi", "type", "framework", "field", "why", "why_vi"}
    if any(not required <= item.keys() or not all(item.get(k) for k in required) for item in items):
        raise ValueError("an RQ example is missing a translated field")
    return items


@cache
def load_rq_templates() -> list[dict]:
    """Load simple English question templates for the question finder."""
    items = json.loads((ROOT / "rq_templates.json").read_text(encoding="utf-8"))
    pairs = [(item.get("type"), item.get("framework")) for item in items]
    if not items or len(set(pairs)) != len(pairs) or any(
        not item.get("type")
        or not item.get("framework")
        or not 2 <= len(item.get("templates", [])) <= 4
        for item in items
    ):
        raise ValueError("invalid RQ template content")
    allowed = {
        "population", "sample", "intervention", "comparison", "outcome", "time_phrase", "exposure",
        "phenomenon", "design", "evaluation", "research_type", "concept", "context",
    }
    for item in items:
        for template in item["templates"]:
            if not isinstance(template, str) or not template.strip():
                raise ValueError("RQ templates must be non-empty strings")
            fields = {field for _, field, _, _ in Formatter().parse(template) if field}
            if not fields <= allowed:
                raise ValueError("an RQ template has an unknown slot")
    return items
