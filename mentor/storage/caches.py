"""Explicit codecs for paid-result caches (kept free of Streamlit imports)."""

from collections import OrderedDict
from dataclasses import asdict


def encode_caches(session_values: dict, caps: dict[str, int]) -> dict:
    from mentor.gym.bank import DrillSentence
    from mentor.gym.drill import Grade
    from mentor.writing.assistant import CheckResult

    out = {}
    for name, cap in caps.items():
        src = session_values.get(name)
        if not isinstance(src, dict):
            continue
        kept = OrderedDict()
        for key, val in src.items():
            if not isinstance(key, str):
                continue
            try:
                if name == "assistant_cache" and isinstance(val, CheckResult):
                    val = {"suggestions": [asdict(x) for x in val.suggestions], "dropped": val.dropped}
                elif name == "gym_grade_cache" and isinstance(val, Grade):
                    val = asdict(val)
                elif name == "gym_topic_cache" and isinstance(val, list):
                    val = [asdict(x) if isinstance(x, DrillSentence) else x for x in val]
                import json

                val = json.loads(json.dumps(val, ensure_ascii=False, allow_nan=False))
                kept[key] = val
            except (TypeError, ValueError):
                continue
        if kept:
            out[name] = dict(list(kept.items())[-cap:])
    return out


def decode_caches(raw: dict, caps: dict[str, int]) -> dict[str, OrderedDict]:
    from mentor.gym.bank import DrillSentence
    from mentor.gym.drill import Grade, Issue
    from mentor.writing.assistant import CheckResult, Suggestion

    result = {}
    for name, cap in caps.items():
        src = raw.get(name) if isinstance(raw, dict) else None
        if not isinstance(src, dict):
            continue
        kept = OrderedDict()
        for key, val in src.items():
            if not isinstance(key, str) or not isinstance(val, (dict, list)):
                continue
            try:
                if name == "assistant_cache":
                    if (
                        not isinstance(val.get("suggestions"), list)
                        or not isinstance(val.get("dropped"), int)
                        or isinstance(val.get("dropped"), bool)
                        or val["dropped"] < 0
                    ):
                        continue
                    if not all(_valid_suggestion(x) for x in val["suggestions"]):
                        continue
                    val = CheckResult(tuple(Suggestion(**x) for x in val["suggestions"]), val["dropped"])
                elif name == "gym_grade_cache":
                    if not isinstance(val.get("issues"), list):
                        continue
                    if not _valid_grade(val):
                        continue
                    val = Grade(
                        val["score"],
                        val["band"],
                        val["meaning_kept"],
                        tuple(Issue(**x) for x in val["issues"]),
                        val["passed"],
                    )
                elif name == "gym_topic_cache":
                    if not isinstance(val, list) or len(val) != 10:
                        continue
                    if not all(_valid_drill_sentence(x) for x in val):
                        continue
                    val = [DrillSentence(**x) for x in val]
                elif name in {"live_cache", "stage_suggest_cache", "methods_review_cache"}:
                    if name == "live_cache" and not isinstance(val, dict):
                        continue
                    if name != "live_cache" and not isinstance(val, list):
                        continue
                    if name == "live_cache" and not _valid_live_entry(val):
                        continue
                    if name == "stage_suggest_cache" and (
                        not val or not all(_valid_suggestion_entry(item) for item in val)
                    ):
                        continue
                    if name == "methods_review_cache" and not all(_valid_review_entry(item) for item in val):
                        continue
                else:
                    continue
                kept[key] = val
            except Exception:
                continue
        if kept:
            result[name] = OrderedDict(list(kept.items())[-cap:])
    return result


def _valid_suggestion(item):
    from mentor.writing.assistant import CHECK_KINDS

    return (
        isinstance(item, dict)
        and all(isinstance(item.get(key), str) for key in ("kind", "original", "fix", "reason"))
        and item["kind"] in CHECK_KINDS
        and all(
            isinstance(item.get(key), int) and not isinstance(item.get(key), bool) for key in ("start", "end")
        )
        and 0 <= item["start"] <= item["end"]
    )


def _valid_grade(value):
    return (
        isinstance(value.get("score"), int)
        and not isinstance(value.get("score"), bool)
        and 0 <= value["score"] <= 100
        and isinstance(value.get("band"), str)
        and value["band"] in {"excellent", "good", "needs_work", "meaning_changed"}
        and isinstance(value.get("meaning_kept"), bool)
        and isinstance(value.get("passed"), bool)
        and all(_valid_issue(issue) for issue in value.get("issues", []))
    )


def _valid_issue(item):
    return (
        isinstance(item, dict)
        and all(isinstance(item.get(key), str) for key in ("original", "fix", "kind", "reason"))
        and item["kind"] in {"grammar", "word_choice", "register", "meaning"}
        and all(
            isinstance(item.get(key), int) and not isinstance(item.get(key), bool) for key in ("start", "end")
        )
        and 0 <= item["start"] <= item["end"]
    )


def _valid_drill_sentence(item):
    from mentor.gym.bank import SKILLS

    return (
        isinstance(item, dict)
        and all(isinstance(item.get(key), str) for key in ("id", "text", "skill", "example"))
        and item["skill"] in SKILLS
        and isinstance(item.get("difficulty"), int)
        and not isinstance(item.get("difficulty"), bool)
        and 1 <= item["difficulty"] <= 5
    )


def _valid_live_entry(item):
    from mentor.writing.live import LIVE_KINDS, LiveItem

    return (
        isinstance(item, dict)
        and set(item) == {"status", "items"}
        and item.get("status") in {"ok", "failed", "skipped"}
        and isinstance(item.get("items"), list)
        and all(
            _valid_dataclass_mapping(part, LiveItem) and part["kind"] in LIVE_KINDS
            for part in item["items"]
        )
    )


def _valid_dataclass_mapping(value, cls):
    from dataclasses import fields
    from typing import get_type_hints

    if not isinstance(value, dict) or set(value) != {field.name for field in fields(cls)}:
        return False
    hints = get_type_hints(cls)
    return all(isinstance(value[field.name], hints[field.name]) for field in fields(cls))


def _valid_suggestion_entry(value):
    from mentor.stages_work.suggest import FRAMEWORKS, GAP_TYPES, RQ_TYPES

    return (
        isinstance(value, dict)
        and set(value) == {"angle", "gap_type", "how_to_verify"}
        and isinstance(value["angle"], str)
        and bool(value["angle"])
        and value["gap_type"] in GAP_TYPES
        and isinstance(value["how_to_verify"], str)
        and bool(value["how_to_verify"])
    ) or (
        isinstance(value, dict)
        and set(value) == {"question", "type", "framework"}
        and isinstance(value["question"], str)
        and bool(value["question"])
        and value["type"] in RQ_TYPES
        and value["framework"] in FRAMEWORKS
    )


def _valid_review_entry(value):
    from mentor.methods.review import REVIEW_KINDS

    return (
        isinstance(value, dict)
        and set(value) == {"n", "kind", "fix", "reason"}
        and isinstance(value["n"], int)
        and not isinstance(value["n"], bool)
        and value["n"] > 0
        and value["kind"] in REVIEW_KINDS
        and isinstance(value["fix"], str)
        and isinstance(value["reason"], str)
    )
