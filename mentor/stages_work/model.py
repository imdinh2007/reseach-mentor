"""Tolerant, size-bounded loading for stage workspace data."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from mentor.stages import STAGE_IDS


def _text(value: object, cap: int) -> str:
    return value if isinstance(value, str) and len(value) <= cap else ""


def _unique_id(value: object, used: set[str], prefix: str, index: int) -> str:
    """Keep a valid unique id, otherwise make a stable id from its row position."""
    candidate = (
        value if isinstance(value, str) and value.strip() and len(value) <= 64 else f"{prefix}-{index + 1}"
    )
    if candidate in used:
        candidate = f"{prefix}-{index + 1}"
    suffix = 2
    base = candidate
    while candidate in used:
        candidate = f"{base}-{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _valid_iso_date(value: object) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def valid_http_url(value: object) -> bool:
    """Validate a complete HTTP(S) URL without letting malformed IPv6 escape."""
    if not isinstance(value, str) or not value or len(value) > 2000:
        return False
    try:
        parsed = urlsplit(value)
        if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
            return False
        _port = parsed.port  # Accessing this validates malformed and out-of-range ports.
        return True
    except ValueError:
        return False


def clean_ticks(data: object, limits: dict) -> dict:
    """Keep only stable checklist ids and boolean values."""
    if not isinstance(data, dict):
        return {}
    ticks = data.get("ticks", {})
    if not isinstance(ticks, dict):
        return {}
    cleaned = {
        key: value
        for key, value in list(ticks.items())[:100]
        if isinstance(key, str) and len(key) <= 80 and isinstance(value, bool)
    }
    return {"ticks": cleaned} if cleaned else {}


def clean_topic_gap(data: object, limits: dict) -> dict:
    """Load the stage 1 worksheet, keywords, notes, and accepted ideas."""
    if not isinstance(data, dict):
        return {}
    out = clean_ticks(data, limits)
    cap = limits["slot_chars"]
    text_fields = (
        "broad_area",
        "sub_area",
        "population",
        "context",
        "angle",
        "focused_topic",
        "known",
        "unknown",
        "gap_context",
        "why",
        "gap_statement",
    )
    for key in text_fields:
        value = _text(
            data.get(key), limits["statement_chars"] if key in {"gap_statement", "focused_topic"} else cap
        )
        if value:
            out[key] = value

    used: set[str] = set()
    concepts = data.get("concepts", [])
    if isinstance(concepts, list):
        cleaned = []
        for index, item in enumerate(concepts[: limits["max_concepts"]]):
            if not isinstance(item, dict):
                continue
            synonyms = item.get("synonyms", [])
            synonyms = synonyms if isinstance(synonyms, list) else []
            synonym_rows = []
            used_synonyms: set[str] = set()
            for synonym_index, synonym in enumerate(synonyms[: limits["max_synonyms"]]):
                if isinstance(synonym, str):
                    synonym_text, synonym_id = synonym, None
                elif isinstance(synonym, dict):
                    synonym_text, synonym_id = synonym.get("text"), synonym.get("id")
                else:
                    continue
                if isinstance(synonym_text, str) and len(synonym_text) <= limits["term_chars"]:
                    synonym_rows.append(
                        {
                            "id": _unique_id(synonym_id, used_synonyms, "synonym", synonym_index),
                            "text": synonym_text,
                        }
                    )
            cleaned.append(
                {
                    "id": _unique_id(item.get("id"), used, "concept", index),
                    "main": _text(item.get("main"), limits["term_chars"]),
                    "synonyms": synonym_rows,
                }
            )
        if cleaned:
            out["concepts"] = cleaned

    notes = data.get("gap_notes", [])
    if isinstance(notes, list):
        cleaned_notes = []
        used_notes: set[str] = set()
        for index, item in enumerate(notes[: limits["max_gap_notes"]]):
            if not isinstance(item, dict):
                continue
            row = {
                k: _text(item.get(k), limits["note_chars"] if k == "missing" else (4 if k == "year" else 500))
                for k in ("title", "url", "doi", "year", "missing")
            }
            row["id"] = _unique_id(item.get("id"), used_notes, "note", index)
            cleaned_notes.append(row)
        if cleaned_notes:
            out["gap_notes"] = cleaned_notes

    ideas = data.get("ideas", [])
    if isinstance(ideas, list):
        cleaned_ideas = []
        used_ideas: set[str] = set()
        for index, item in enumerate(ideas[: limits["max_ideas"]]):
            if not isinstance(item, dict):
                continue
            angle = _text(item.get("angle"), limits["term_chars"] * 4)
            gap_type = item.get("gap_type")
            if (
                not angle
                or not isinstance(gap_type, str)
                or gap_type
                not in {
                    "evidence",
                    "knowledge",
                    "practical",
                    "methodological",
                    "empirical",
                    "theoretical",
                    "population",
                }
            ):
                continue
            cleaned_ideas.append(
                {
                    "id": _unique_id(item.get("id"), used_ideas, "idea", index),
                    "angle": angle,
                    "gap_type": gap_type,
                }
            )
        if cleaned_ideas:
            out["ideas"] = cleaned_ideas

    gap_type = data.get("gap_type")
    if isinstance(gap_type, str) and gap_type in {
        "evidence",
        "knowledge",
        "practical",
        "methodological",
        "empirical",
        "theoretical",
        "population",
    }:
        out["gap_type"] = gap_type
    significance = data.get("significance", {})
    if isinstance(significance, dict):
        cleaned = {}
        for key in ("benefit", "change", "now"):
            value = significance.get(key)
            if isinstance(value, bool):
                cleaned[key] = value
            note = significance.get(f"{key}_note")
            if isinstance(note, str) and len(note) <= limits["note_chars"]:
                cleaned[f"{key}_note"] = note
        if cleaned:
            out["significance"] = cleaned
    return out


def clean_research_questions(data: object, limits: dict) -> dict:
    """Load the stage 2 question choices while dropping malformed values."""
    if not isinstance(data, dict):
        return {}
    out = clean_ticks(data, limits)
    main = _text(data.get("main_rq"), limits["question_chars"])
    if main:
        out["main_rq"] = main
    valid_types = {
        "descriptive",
        "comparative",
        "relational",
        "causal_effect",
        "experience",
        "process",
        "evaluation",
    }
    for key in ("main_rq_type", "question_type"):
        value = data.get(key)
        if isinstance(value, str) and value in valid_types:
            out[key] = value
    framework = data.get("framework")
    if isinstance(framework, str) and framework in {"pico", "peo", "spider", "pcc"}:
        out["framework"] = framework
    allowed_slots = {
        "population",
        "intervention",
        "comparison",
        "outcome",
        "time",
        "phenomenon",
        "design",
        "evaluation",
        "research_type",
        "concept",
        "context",
        "sample",
        "exposure",
    }
    slots = data.get("slots", {})
    if isinstance(slots, dict):
        cleaned_slots = {
            key: value
            for key, value in slots.items()
            if isinstance(key, str)
            and key in allowed_slots
            and isinstance(value, str)
            and len(value) <= limits["slot_chars"]
        }
        if cleaned_slots:
            out["slots"] = cleaned_slots
    sub = data.get("sub_rqs", [])
    if isinstance(sub, list):
        cleaned_sub = []
        used: set[str] = set()
        for index, item in enumerate(sub[: limits["max_sub_questions"]]):
            if isinstance(item, str):
                text, ident = item, None
            elif isinstance(item, dict):
                text, ident = item.get("text"), item.get("id")
            else:
                continue
            if isinstance(text, str) and len(text) <= limits["question_chars"] and text:
                cleaned_sub.append({"id": _unique_id(ident, used, "sub", index), "text": text})
        if cleaned_sub:
            out["sub_rqs"] = cleaned_sub
    finer = data.get("finer", {})
    if isinstance(finer, dict):
        cleaned = {
            key: finer[key]
            for key in ("feasible", "interesting", "novel", "ethical", "relevant")
            if isinstance(finer.get(key), bool)
        }
        if cleaned:
            out["finer"] = cleaned
    hypotheses = data.get("hypotheses", {})
    if isinstance(hypotheses, dict):
        cleaned = {
            key: value
            for key in ("h1", "h0")
            if isinstance((value := hypotheses.get(key)), str) and len(value) <= limits["question_chars"] * 2
        }
        if cleaned:
            out["hypotheses"] = cleaned
    inputs = data.get("hypothesis_inputs", {})
    if isinstance(inputs, dict):
        cleaned_inputs = {
            key: value
            for key in ("group", "comparison", "outcome", "population")
            if isinstance((value := inputs.get(key)), str) and len(value) <= limits["slot_chars"]
        }
        direction = inputs.get("direction")
        if isinstance(direction, str) and direction in {
            "higher",
            "lower",
            "positive",
            "negative",
            "non_directional",
        }:
            cleaned_inputs["direction"] = direction
        if cleaned_inputs:
            out["hypothesis_inputs"] = cleaned_inputs
    return out


def clean_literature_review(data: object, limits: dict) -> dict:
    """Load the literature matrix and search notes while dropping malformed rows."""
    if not isinstance(data, dict):
        return {}
    from mentor.stages_work.content import load_databases, load_review_structures

    out = clean_ticks(data, limits)
    database_ids = {x["id"] for x in load_databases()}
    theme_rows, themes, used = [], set(), set()
    for i, row in enumerate(data.get("themes", []) if isinstance(data.get("themes"), list) else []):
        if not isinstance(row, dict) or len(theme_rows) >= limits["max_themes"]:
            continue
        name = _text(row.get("name"), limits["term_chars"])
        if not name:
            continue
        ident = _unique_id(row.get("id"), used, "theme", i)
        theme_rows.append({"id": ident, "name": name})
        themes.add(ident)
    if theme_rows:
        out["themes"] = theme_rows
    source_rows, used_sources = [], set()
    for i, row in enumerate(data.get("sources", []) if isinstance(data.get("sources"), list) else []):
        if not isinstance(row, dict) or len(source_rows) >= limits["max_sources"]:
            continue
        fields = {}
        for key in ("authors", "title", "venue", "doi", "url", "method", "sample", "finding", "limitation"):
            cap = (
                limits["slot_chars"]
                if key in {"authors", "title", "venue"}
                else (200 if key == "doi" else limits["cell_chars"])
            )
            value = row.get(key, "")
            fields[key] = value if isinstance(value, str) and len(value) <= cap else ""
        # A malformed year is isolated to that field; the source still carries its notes.
        year = row.get("year", "")
        if isinstance(year, int) and not isinstance(year, bool):
            year = str(year)
        if not isinstance(year, str) or (
            year and (not re.fullmatch(r"[0-9]{4}", year) or not 1900 <= int(year) <= 2100)
        ):
            year = ""
        fields["year"] = year
        origin = row.get("origin", "manual")
        if not isinstance(origin, str) or origin not in {"search", "template", "gap_note", "manual"}:
            origin = "manual"
        has_id = isinstance(row.get("id"), str) and bool(row["id"].strip())
        if not fields["title"] and not has_id:
            continue
        cells = row.get("cells", {})
        cells = (
            {
                key: value
                for key, value in cells.items()
                if key in themes and isinstance(value, str) and len(value) <= limits["cell_chars"]
            }
            if isinstance(cells, dict)
            else {}
        )
        ident = _unique_id(row.get("id"), used_sources, "source", i)
        source_rows.append(
            {
                "id": ident,
                **fields,
                "origin": origin,
                "checked": row.get("checked", False)
                if isinstance(row.get("checked", False), bool)
                else False,
                "cells": cells,
            }
        )
    if source_rows:
        out["sources"] = source_rows
    for key in ("inclusion", "exclusion"):
        values = data.get(key, [])
        if isinstance(values, list):
            rows, ids = [], set()
            for i, row in enumerate(values):
                text = row if isinstance(row, str) else row.get("text") if isinstance(row, dict) else None
                if (
                    isinstance(text, str)
                    and text
                    and len(text) <= limits["criterion_chars"]
                    and len(rows) < limits["max_criteria"]
                ):
                    rows.append(
                        {
                            "id": _unique_id(row.get("id") if isinstance(row, dict) else None, ids, key, i),
                            "text": text,
                        }
                    )
            if rows:
                out[key] = rows
    db = data.get("databases", [])
    if isinstance(db, list):
        selected = [x for x in db if isinstance(x, str) and x in database_ids]
        if selected:
            out["databases"] = list(dict.fromkeys(selected))
    for key in ("from_year", "to_year"):
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and 1900 <= value <= 2100:
            out[key] = value
    logs, log_ids = [], set()
    for i, row in enumerate(data.get("search_log", []) if isinstance(data.get("search_log"), list) else []):
        if not isinstance(row, dict) or len(logs) >= limits["max_search_log"]:
            continue
        if not _valid_iso_date(row.get("date")):
            continue
        try:
            parsed_date = date.fromisoformat(row.get("date", ""))
        except (TypeError, ValueError):
            continue
        if (
            not isinstance(row.get("database"), str)
            or row.get("database") not in database_ids
            or not isinstance(row.get("query"), str)
            or len(row["query"]) > limits["query_chars"]
        ):
            continue
        result = row.get("results")
        if not isinstance(result, int) or isinstance(result, bool) or result < 0:
            continue
        filters = row.get("filters", "")
        if not isinstance(filters, str) or len(filters) > limits["criterion_chars"]:
            continue
        logs.append(
            {
                "id": _unique_id(row.get("id"), log_ids, "log", i),
                "database": row["database"],
                "date": parsed_date.isoformat(),
                "query": row["query"],
                "filters": filters,
                "results": result,
            }
        )
    if logs:
        out["search_log"] = logs
    review = data.get("review_structure")
    if isinstance(review, str) and review in {x["id"] for x in load_review_structures()}:
        out["review_structure"] = review
    prisma = data.get("prisma")
    if isinstance(prisma, dict):
        clean, used_reasons = {}, set()
        for key in (
            "databases",
            "registers",
            "duplicates",
            "automation",
            "other_removed",
            "screened",
            "screen_excluded",
            "sought",
            "not_retrieved",
            "assessed",
            "studies",
            "reports",
        ):
            val = prisma.get(key)
            if isinstance(val, int) and not isinstance(val, bool) and 0 <= val <= 1_000_000:
                clean[key] = val
        reasons = []
        for i, row in enumerate(prisma.get("reasons", []) if isinstance(prisma.get("reasons"), list) else []):
            if not isinstance(row, dict) or len(reasons) >= limits["max_prisma_reasons"]:
                continue
            reason, n = row.get("reason"), row.get("n")
            if (
                isinstance(reason, str)
                and reason.strip()
                and len(reason) <= limits["term_chars"]
                and (n is None or (isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 1_000_000))
            ):
                reasons.append(
                    {"id": _unique_id(row.get("id"), used_reasons, "reason", i), "reason": reason, "n": n}
                )
        if isinstance(prisma.get("reasons"), list):
            clean["reasons"] = reasons
        if clean:
            out["prisma"] = clean
    return out


def clean_outline(data: object, limits: dict, matrix_ids: set[str] | None = None) -> dict:
    """Load an outline, validating ids and removing source links that no longer exist."""
    if not isinstance(data, dict):
        return {}
    from mentor.stages_work.content import load_paper_types

    out = clean_ticks(data, limits)
    types = load_paper_types()
    type_ids = {x["id"] for x in types}
    paper_type = data.get("paper_type")
    if isinstance(paper_type, str) and paper_type in type_ids:
        out["paper_type"] = paper_type
    if isinstance(data.get("budget_source"), str) and data["budget_source"] in {"guide", "references"}:
        out["budget_source"] = data["budget_source"]
    word_limit = data.get("word_limit")
    if (
        isinstance(word_limit, int)
        and not isinstance(word_limit, bool)
        and 0 <= word_limit <= limits["max_word_limit"]
    ):
        out["word_limit"] = word_limit
    all_type_sections = {s["id"] for typ in types for s in typ["sections"]}
    sections, used_sections = [], set()
    valid_matrix = matrix_ids or set()
    for i, row in enumerate(data.get("sections", []) if isinstance(data.get("sections"), list) else []):
        if not isinstance(row, dict) or len(sections) >= limits["max_sections"]:
            continue
        raw_heading = row.get("heading", "")
        heading = (
            raw_heading if isinstance(raw_heading, str) and len(raw_heading) <= limits["slot_chars"] else ""
        )
        raw_target = row.get("target_words", 0)
        target = (
            raw_target
            if isinstance(raw_target, int) and not isinstance(raw_target, bool) and raw_target >= 0
            else 0
        )
        raw_type_id = row.get("type_section_id", "")
        type_id = raw_type_id if isinstance(raw_type_id, str) and raw_type_id in all_type_sections else ""
        has_id = isinstance(row.get("id"), str) and bool(row["id"].strip())
        if not heading and not has_id:
            continue
        sid = _unique_id(row.get("id"), used_sections, "section", i)
        section = {"id": sid, "type_section_id": type_id, "heading": heading, "target_words": target}
        claims, used_claims = [], set()
        for j, claim in enumerate(row.get("claims", []) if isinstance(row.get("claims"), list) else []):
            if not isinstance(claim, dict) or len(claims) >= limits["max_claims"]:
                continue
            text, links = claim.get("text", ""), claim.get("sources", [])
            if not isinstance(text, str) or len(text) > limits["claim_chars"]:
                continue
            claims.append(
                {
                    "id": _unique_id(claim.get("id"), used_claims, "claim", j),
                    "text": text,
                    "sources": list(
                        dict.fromkeys(x for x in links if isinstance(x, str) and x in valid_matrix)
                    )
                    if isinstance(links, list)
                    else [],
                }
            )
        if claims:
            section["claims"] = claims
        figures, used_figures = [], set()
        for j, figure in enumerate(row.get("figures", []) if isinstance(row.get("figures"), list) else []):
            if not isinstance(figure, dict) or len(figures) >= limits["max_figures"]:
                continue
            if (
                not isinstance(figure.get("kind"), str)
                or figure.get("kind") not in {"figure", "table"}
                or not isinstance(figure.get("caption", ""), str)
                or len(figure.get("caption", "")) > limits["slot_chars"]
            ):
                continue
            figures.append(
                {
                    "id": _unique_id(figure.get("id"), used_figures, "figure", j),
                    "kind": figure["kind"],
                    "caption": figure.get("caption", ""),
                }
            )
        if figures:
            section["figures"] = figures
        sections.append(section)
    if sections:
        out["sections"] = sections
    return out


def clean_drafting(data: object, limits: dict, section_ids: set[str]) -> dict:
    """Keep bounded tracker and log fields, dropping rows linked to old sections."""
    if not isinstance(data, dict):
        return {}
    out = clean_ticks(data, limits)
    tracker = {}
    raw = data.get("tracker", {})
    if isinstance(raw, dict):
        for sid, row in raw.items():
            if sid not in section_ids or not isinstance(row, dict):
                continue
            words, status, source = row.get("current_words"), row.get("status"), row.get("source")
            if isinstance(words, int) and not isinstance(words, bool) and 0 <= words <= 1000000:
                value = {"current_words": words}
                if isinstance(status, str) and status in {"not_started", "drafting", "drafted", "revised"}:
                    value["status"] = status
                if isinstance(source, str) and source in {"draft", "paste", "manual"}:
                    value["source"] = source
                if isinstance(row.get("updated"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["updated"]):
                    value["updated"] = row["updated"]
                tracker[sid] = value
    if tracker:
        out["tracker"] = tracker
    moves = data.get("moves")
    if isinstance(moves, dict):
        clean_moves = {}
        for sid, indexes in moves.items():
            if sid in section_ids and isinstance(indexes, list):
                clean_moves[sid] = sorted(
                    {
                        value
                        for value in indexes
                        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 19
                    }
                )
        if clean_moves:
            out["moves"] = clean_moves
    functions = data.get("section_functions")
    if isinstance(functions, dict):
        valid_functions = {
            "introduction",
            "literature_review",
            "methods",
            "results",
            "discussion",
            "conclusion",
        }
        clean_functions = {
            sid: value
            for sid, value in functions.items()
            if sid in section_ids and isinstance(value, str) and value in valid_functions
        }
        if clean_functions:
            out["section_functions"] = clean_functions
    rows = []
    used = set()
    for i, row in enumerate(data.get("log", []) if isinstance(data.get("log"), list) else []):
        if not isinstance(row, dict) or len(rows) >= limits["max_log_entries"]:
            continue
        words, total = row.get("words"), row.get("total")
        if not isinstance(words, int) or isinstance(words, bool) or not 0 <= words <= 100000:
            continue
        if not _valid_iso_date(row.get("date")):
            continue
        section = row.get("section_id")
        if section is not None and (not isinstance(section, str) or section not in section_ids):
            section = None
        note = row.get("note", "")
        if not isinstance(note, str) or len(note) > limits["log_note_chars"]:
            note = ""
        if total is not None and (not isinstance(total, int) or isinstance(total, bool) or total < 0):
            total = None
        rows.append(
            {
                "id": _unique_id(row.get("id"), used, "log", i),
                "date": row["date"],
                "words": words,
                "section_id": section,
                "note": note,
                "total": total,
            }
        )
    if rows:
        out["log"] = rows
    return out


def clean_revision(data: object, limits: dict) -> dict:
    """Load revision summaries and bounded student-authored logs."""
    if not isinstance(data, dict):
        return {}
    out = clean_ticks(data, limits)
    review_ticks = data.get("reviewer_ticks")
    if isinstance(review_ticks, dict):
        valid = {"novelty", "contribution", "rigour", "claims", "limitations", "clarity", "references"}
        clean = {
            key: value for key, value in review_ticks.items() if key in valid and isinstance(value, bool)
        }
        if clean:
            out["reviewer_ticks"] = clean
    summary = data.get("diagnostics")
    if isinstance(summary, dict):
        keys = (
            "words",
            "sentences",
            "long_sentences",
            "hedges",
            "boosters",
            "first_person",
            "repeated",
            "weak_words",
            "undefined_abbreviations",
            "figure_table_issues",
        )
        clean = {
            k: summary[k]
            for k in keys
            if isinstance(summary.get(k), int) and not isinstance(summary.get(k), bool) and summary[k] >= 0
        }
        if isinstance(summary.get("avg_sentence_words"), (int, float)) and not isinstance(
            summary.get("avg_sentence_words"), bool
        ):
            clean["avg_sentence_words"] = round(summary["avg_sentence_words"], 1)
        if (
            isinstance(summary.get("passive_share"), (int, float))
            and not isinstance(summary.get("passive_share"), bool)
            and 0 <= summary["passive_share"] <= 1
        ):
            clean["passive_share"] = summary["passive_share"]
        if isinstance(summary.get("date"), str):
            clean["date"] = summary["date"]
        if clean:
            out["diagnostics"] = clean
    citation = data.get("citation_check")
    if (
        isinstance(citation, dict)
        and isinstance(citation.get("style"), str)
        and citation["style"] in {"author-year", "numeric"}
    ):
        clean = {"style": citation["style"]}
        for k in ("cited", "listed", "cited_not_listed", "listed_not_cited", "year_mismatches"):
            v = citation.get(k)
            if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                clean[k] = v
        if isinstance(citation.get("order_ok"), bool):
            clean["order_ok"] = citation["order_ok"]
        if isinstance(citation.get("date"), str):
            clean["date"] = citation["date"]
        out["citation_check"] = clean
    for key, _cap, max_rows in (
        ("log", limits["change_chars"], limits["max_revision_log"]),
        ("responses", limits["review_text_chars"], limits["max_review_comments"]),
    ):
        rows = []
        used = set()
        for i, row in enumerate(data.get(key, []) if isinstance(data.get(key), list) else []):
            if not isinstance(row, dict) or len(rows) >= max_rows:
                continue
            fields = (
                ("section", "change", "reason")
                if key == "log"
                else ("reviewer", "comment", "response", "change", "location")
            )
            item = {}
            for field_name in fields:
                value = row.get(field_name, "")
                cap = (
                    100
                    if field_name in {"section", "location"}
                    else (
                        limits["change_chars"]
                        if field_name in {"change", "reason"}
                        else limits["review_text_chars"]
                    )
                )
                if isinstance(value, str) and len(value) <= cap:
                    item[field_name] = value
            item["id"] = _unique_id(row.get("id"), used, key, i)
            if _valid_iso_date(row.get("date")):
                item["date"] = row["date"]
            if key == "responses":
                reviewer = row.get("reviewer")
                allowed_reviewers = {*(f"R{n}" for n in range(1, 10)), "Editor"}
                item["reviewer"] = (
                    reviewer if isinstance(reviewer, str) and reviewer in allowed_reviewers else "Editor"
                )
                if isinstance(row.get("status"), str) and row["status"] in {"todo", "done"}:
                    item["status"] = row["status"]
            rows.append(item)
        if rows:
            out[key] = rows
    return out


def clean_submission(data: object, limits: dict) -> dict:
    """Validate submission fields independently so one bad value cannot erase others."""
    if not isinstance(data, dict):
        return {}
    out = clean_ticks(data, limits)
    journal = data.get("journal")
    if isinstance(journal, dict):
        clean = {}
        caps = {"name": 200, "url": 2000, "issn": 30, "apc_note": 200}
        for k, cap in caps.items():
            v = journal.get(k)
            if isinstance(v, str) and len(v) <= cap and (k != "url" or not v or valid_http_url(v)):
                clean[k] = v
        for k, allowed in (
            (
                "reference_style",
                {"apa", "harvard", "chicago_author_date", "vancouver", "ieee", "other", "unknown"},
            ),
            ("access", {"subscription", "hybrid", "full_oa", "diamond_oa", "unknown"}),
        ):
            if isinstance(journal.get(k), str) and journal[k] in allowed:
                clean[k] = journal[k]
        for k in ("word_limit",):
            if (
                isinstance(journal.get(k), int)
                and not isinstance(journal[k], bool)
                and 0 <= journal[k] <= 1000000
            ):
                clean[k] = journal[k]
        if isinstance(journal.get("checks"), dict):
            fit_path = Path(__file__).resolve().parents[2] / "data/stages/journal_fit.json"
            valid_check_ids = {row["id"] for row in json.loads(fit_path.read_text(encoding="utf-8"))}
            clean["checks"] = {
                k: v for k, v in journal["checks"].items()
                if isinstance(k, str) and k in valid_check_ids and isinstance(v, bool)
            }
        out["journal"] = clean
    for key, cap in (("abstract", limits["abstract_chars"]), ("title", limits["title_chars"])):
        v = data.get(key)
        if isinstance(v, str) and len(v) <= cap:
            out[key] = v
    word_limit = data.get("abstract_word_limit")
    if (
        isinstance(word_limit, int)
        and not isinstance(word_limit, bool)
        and 1 <= word_limit <= limits["abstract_word_limit"]
    ):
        out["abstract_word_limit"] = word_limit
    if isinstance(data.get("structured"), bool):
        out["structured"] = data["structured"]
    cover = data.get("cover")
    if isinstance(cover, dict):
        fields = (
            "editor_name",
            "journal",
            "manuscript_title",
            "article_type",
            "contribution",
            "why_journal",
            "corresponding_author",
        )
        clean_cover = {
            key: value
            for key, value in cover.items()
            if key in fields and isinstance(value, str) and len(value) <= limits["cover_field_chars"]
        }
        for key in ("not_elsewhere", "authors_approved", "conflicts_declared"):
            if isinstance(cover.get(key), bool):
                clean_cover[key] = cover[key]
        if clean_cover:
            out["cover"] = clean_cover
    declarations = data.get("declarations")
    if isinstance(declarations, list):
        declaration_path = Path(__file__).resolve().parents[2] / "data/stages/declarations.json"
        valid_declaration_ids = {
            row["id"] for row in json.loads(declaration_path.read_text(encoding="utf-8"))
        }
        items = []
        used = set()
        for row in declarations:
            if (not isinstance(row, dict) or not isinstance(row.get("id"), str)
                    or row["id"] not in valid_declaration_ids or row["id"] in used):
                continue
            status = row.get("status")
            note = row.get("note", "")
            used.add(row["id"])
            if len(items) >= len(valid_declaration_ids):
                break
            item = {"id": row["id"]}
            if isinstance(status, str) and status in {"todo", "done", "na"}:
                item["status"] = status
            if isinstance(note, str) and len(note) <= limits["declaration_note_chars"]:
                item["note"] = note
            items.append(item)
        if items:
            out["declarations"] = items
    authors = data.get("authors")
    if isinstance(authors, list):
        roles = {
            "Conceptualization",
            "Data curation",
            "Formal analysis",
            "Funding acquisition",
            "Investigation",
            "Methodology",
            "Project administration",
            "Resources",
            "Software",
            "Supervision",
            "Validation",
            "Visualization",
            "Writing – original draft",
            "Writing – review & editing",
        }
        cleaned = []
        for row in authors[: limits["max_authors"]]:
            if not isinstance(row, dict) or not isinstance(row.get("name"), str) or len(row["name"]) > 100:
                continue
            row_roles = row.get("roles", [])
            if not isinstance(row_roles, list):
                row_roles = []
            cleaned.append(
                {
                    "name": row["name"],
                    "roles": list(dict.fromkeys(x for x in row_roles if isinstance(x, str) and x in roles)),
                }
            )
        if cleaned:
            out["authors"] = cleaned
    keywords = data.get("keywords")
    if isinstance(keywords, list):
        cleaned = []
        seen = set()
        for v in keywords:
            if (
                isinstance(v, str)
                and len(v) <= 60
                and v.casefold() not in seen
                and len(cleaned) < limits["max_keywords"]
            ):
                cleaned.append(v)
                seen.add(v.casefold())
        if cleaned:
            out["keywords"] = cleaned
    return out


def clean_stage_work(data: object, limits: dict) -> dict[str, dict]:
    """Drop unknown stages and clean each known stage independently."""
    if not isinstance(data, dict):
        return {}
    cleaners = {
        "topic_gap": clean_topic_gap,
        "research_questions": clean_research_questions,
        "literature_review": clean_literature_review,
    }
    result = {}
    order = (
        "topic_gap",
        "research_questions",
        "literature_review",
        "methodology",
        "outline",
        "drafting",
        "revision",
        "submission",
    )
    for stage_id in [*order, *(x for x in data if x not in order)]:
        value = data.get(stage_id)
        if not isinstance(stage_id, str) or stage_id not in STAGE_IDS:
            continue
        if stage_id == "outline":
            lr = result.get("literature_review", {})
            cleaned = clean_outline(value, limits, {x["id"] for x in lr.get("sources", [])})
        elif stage_id == "drafting":
            cleaned = clean_drafting(
                value, limits, {x["id"] for x in result.get("outline", {}).get("sections", [])}
            )
        elif stage_id == "revision":
            cleaned = clean_revision(value, limits)
        elif stage_id == "submission":
            cleaned = clean_submission(value, limits)
        else:
            cleaned = cleaners.get(stage_id, clean_ticks)(value, limits)
        if cleaned:
            result[stage_id] = cleaned
    return result
