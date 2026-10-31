"""Tolerant, size-bounded loading for stage workspace data."""

from __future__ import annotations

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


def clean_stage_work(data: object, limits: dict) -> dict[str, dict]:
    """Drop unknown stages and clean each known stage independently."""
    if not isinstance(data, dict):
        return {}
    cleaners = {"topic_gap": clean_topic_gap, "research_questions": clean_research_questions}
    result = {}
    for stage_id, value in data.items():
        if not isinstance(stage_id, str) or stage_id not in STAGE_IDS:
            continue
        cleaned = cleaners.get(stage_id, clean_ticks)(value, limits)
        if cleaned:
            result[stage_id] = cleaned
    return result
