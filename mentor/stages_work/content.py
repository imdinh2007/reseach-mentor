"""Cached validation for the hand-written stage workspace content."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from string import Formatter

from mentor.scholar.structure import ROLE_WORDS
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
        "search_strategy_set",
        "matrix_ready",
        "sources_checked",
        "themes_mapped",
        "approach_chosen",
        "design_chosen",
        "analysis_planned",
        "design_aligned",
        "paper_type_set",
        "outline_sections",
        "word_budget_set",
        "claims_linked",
        "sections_drafted",
        "moves_checked",
        "writing_logged",
        "diagnostics_run",
        "citations_checked",
        "revision_logged",
        "journal_fit_done",
        "abstract_checked",
        "declarations_done",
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
    if (
        not items
        or len(set(pairs)) != len(pairs)
        or any(
            not item.get("type") or not item.get("framework") or not 2 <= len(item.get("templates", [])) <= 4
            for item in items
        )
    ):
        raise ValueError("invalid RQ template content")
    allowed = {
        "population",
        "sample",
        "intervention",
        "comparison",
        "outcome",
        "time_phrase",
        "exposure",
        "phenomenon",
        "design",
        "evaluation",
        "research_type",
        "concept",
        "context",
    }
    for item in items:
        for template in item["templates"]:
            if not isinstance(template, str) or not template.strip():
                raise ValueError("RQ templates must be non-empty strings")
            fields = {field for _, field, _, _ in Formatter().parse(template) if field}
            if not fields <= allowed:
                raise ValueError("an RQ template has an unknown slot")
    return items


@cache
def load_databases() -> list[dict]:
    """Load ordered literature databases and validate their syntax labels."""
    items = json.loads((ROOT / "databases.json").read_text(encoding="utf-8"))
    if len(items) != 10 or len({x.get("id") for x in items}) != len(items):
        raise ValueError("databases must contain ten unique rows")
    allowed = {"free", "free_account", "library"}
    syntaxes = {"scholar", "openalex", "scopus", "wos", "simple"}
    for row in items:
        if (
            not all(row.get(k) for k in ("id", "title", "url", "note", "note_vi"))
            or row.get("tier") not in allowed
            or row.get("syntax") not in syntaxes
        ):
            raise ValueError("invalid database row")
    return items


@cache
def load_review_structures() -> list[dict]:
    """Load translated review paragraph patterns."""
    items = json.loads((ROOT / "review_structures.json").read_text(encoding="utf-8"))
    if len(items) != 4 or {x.get("id") for x in items} != {
        "thematic",
        "chronological",
        "methodological",
        "theoretical",
    }:
        raise ValueError("review structure ids are invalid")
    for item in items:
        for key in ("title", "title_vi", "when", "when_vi"):
            if not item.get(key):
                raise ValueError("review structure translation missing")
        for paragraph in item.get("paragraphs", []):
            if not all(paragraph.get(k) for k in ("role", "role_vi", "does", "does_vi")):
                raise ValueError("paragraph translation missing")
    return items


@cache
def load_alignment_rules() -> list[dict]:
    """Load translated rule content and reject invalid method ids."""
    items = json.loads((ROOT / "alignment_rules.json").read_text(encoding="utf-8"))
    from mentor.methods.content import load_designs

    rq_types = {
        "descriptive",
        "comparative",
        "relational",
        "causal_effect",
        "experience",
        "process",
        "evaluation",
    }
    approaches = {"quantitative", "qualitative", "mixed"}
    designs = {x.id for x in load_designs()}
    ids = [row.get("id") for row in items]
    if len(ids) != len(set(ids)):
        raise ValueError("alignment rule ids must be unique")
    for row in items:
        if (
            not row.get("id")
            or not row.get("message")
            or not row.get("message_vi")
            or row.get("level") not in {"warning", "info", "ok"}
        ):
            raise ValueError("invalid alignment rule")
        if (
            not set(row.get("rq_types", [])) <= (rq_types | {"all"})
            or not set(row.get("approaches", [])) <= approaches
            or not set(row.get("designs", [])) <= designs
        ):
            raise ValueError("alignment rule refers to unknown ids")
        if len(row["message"].split()) > 30 or len(row["message_vi"].split()) > 30:
            raise ValueError("alignment rule message too long")
    return items


@cache
def load_paper_types() -> list[dict]:
    """Load paper skeletons and validate shares and section roles."""
    items = json.loads((ROOT / "paper_types.json").read_text(encoding="utf-8"))
    if len(items) != 6 or len({x.get("id") for x in items}) != 6:
        raise ValueError("paper types must contain six unique ids")
    roles = set(ROLE_WORDS) | {"other"}
    for item in items:
        for field in ("title", "title_vi", "when", "when_vi"):
            if not item.get(field):
                raise ValueError("paper type translation missing")
        sections = item.get("sections", [])
        section_ids = [section.get("id") for section in sections]
        if (
            not sections
            or len(section_ids) != len(set(section_ids))
            or any(not isinstance(x.get("share"), int) or x["share"] <= 0 for x in sections)
            or sum(x["share"] for x in sections) != 100
        ):
            raise ValueError("paper type shares must be positive integers summing to 100")
        move_sections: dict[str, set[str]] = {}
        for section in sections:
            section_roles = section.get("role", [])
            section_roles = [section_roles] if isinstance(section_roles, str) else section_roles
            if not section_roles or not set(section_roles) <= roles:
                raise ValueError("paper type has an unknown section role")
            for field in ("title", "title_vi", "purpose", "purpose_vi"):
                if not section.get(field):
                    raise ValueError("paper section translation missing")
            if not section.get("moves"):
                raise ValueError("paper section moves missing")
            english_moves = [move.get("text") for move in section["moves"]]
            vietnamese_moves = [move.get("text_vi") for move in section["moves"]]
            if len(english_moves) != len(set(english_moves)) or len(vietnamese_moves) != len(
                set(vietnamese_moves)
            ):
                raise ValueError("duplicate move within a section")
            for move in section["moves"]:
                if not move.get("text") or not move.get("text_vi"):
                    raise ValueError("paper move translation missing")
                move_sections.setdefault(move["text"], set()).add(section["id"])
        if any(len(section_ids) > 2 for section_ids in move_sections.values()):
            raise ValueError("a move is repeated across too many sections")
    return items


def section_moves(section: dict, paper_type: str | None, function_id: str | None = None) -> list[dict]:
    """Resolve moves using both the saved paper type and section id."""
    if paper_type and section.get("type_section_id"):
        row = next((p for p in load_paper_types() if p.get("id") == paper_type), None)
        if row:
            typed = next(
                (s for s in row.get("sections", []) if s.get("id") == section["type_section_id"]),
                None,
            )
            if typed:
                return typed.get("moves", [])
    if function_id:
        import json
        from pathlib import Path

        path = Path(__file__).resolve().parents[2] / "data/stages/section_functions.json"
        row = next(
            (s for s in json.loads(path.read_text(encoding="utf-8")) if s.get("id") == function_id),
            None,
        )
        if row:
            return row.get("moves", [])
    return []
