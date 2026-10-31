"""Validated loaders for the locally authored Methods Lab content."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


class ContentError(ValueError):
    """A methods content file is missing or violates its schema."""


@dataclass(frozen=True)
class Design:
    id: str
    approach: str
    title: str
    title_vi: str
    fits_when: str
    fits_when_vi: str
    watch_out: str
    watch_out_vi: str
    typical_analysis: str
    typical_analysis_vi: str
    sample_guide: str
    sample_guide_vi: str
    aims: tuple[str, ...]
    needs: tuple[str, ...]


@dataclass(frozen=True)
class TestInfo:
    id: str
    title: str
    title_vi: str
    family: str
    assumptions: tuple[str, ...]
    assumptions_vi: tuple[str, ...]
    alternative: str
    effect_size: str
    effect_size_vi: str
    report_template: str
    why: str
    why_vi: str
    runnable: bool


ROOT = Path(__file__).resolve().parents[2] / "data" / "methods"


def _read(name: str) -> dict:
    try:
        data = json.loads((ROOT / name).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContentError(f"Cannot read methods content: {name}") from exc
    if (
        not isinstance(data, dict)
        or isinstance(data.get("version"), bool)
        or data.get("version") != 1
        or not isinstance(data.get("items"), list)
    ):
        raise ContentError(f"Invalid methods content envelope: {name}")
    ids = [item.get("id") for item in data["items"] if isinstance(item, dict)]
    if (
        len(ids) != len(data["items"])
        or any(not isinstance(item_id, str) or not item_id for item_id in ids)
        or len(ids) != len(set(ids))
    ):
        raise ContentError(f"Methods content ids must be unique: {name}")
    return data


@lru_cache(maxsize=1)
def load_designs() -> tuple[Design, ...]:
    items = _read("designs.json")["items"]
    results = []
    for item in items:
        required = (
            "id",
            "approach",
            "title",
            "title_vi",
            "fits_when",
            "fits_when_vi",
            "watch_out",
            "watch_out_vi",
            "typical_analysis",
            "typical_analysis_vi",
            "sample_guide",
            "sample_guide_vi",
        )
        if any(not isinstance(item.get(key), str) or not item[key].strip() for key in required):
            raise ContentError("A design is missing required English or Vietnamese text")
        if item["approach"] not in {"quantitative", "qualitative", "mixed"}:
            raise ContentError(f"Invalid design approach: {item['id']}")
        aims = item.get("aims", [])
        needs = item.get("needs", [])
        if (
            not isinstance(aims, list)
            or any(
                aim not in {"describe", "compare", "relate", "predict", "experiences", "process_case"}
                for aim in aims
            )
            or not isinstance(needs, list)
            or any(need not in {"numbers", "words", "both"} for need in needs)
        ):
            raise ContentError(f"Invalid design aim or data need: {item['id']}")
        results.append(Design(*(item[key] for key in required), tuple(aims), tuple(needs)))
    return tuple(results)


@lru_cache(maxsize=1)
def load_tests() -> tuple[TestInfo, ...]:
    items = _read("tests.json")["items"]
    results = []
    for item in items:
        required = (
            "id",
            "title",
            "title_vi",
            "family",
            "effect_size",
            "effect_size_vi",
            "report_template",
            "why",
            "why_vi",
        )
        if any(not isinstance(item.get(key), str) or not item[key].strip() for key in required):
            raise ContentError("A test entry is missing required text")
        if item["family"] not in {"parametric", "nonparametric", "categorical", "regression"}:
            raise ContentError(f"Invalid test family: {item['id']}")
        assumptions = item.get("assumptions", [])
        assumptions_vi = item.get("assumptions_vi", [])
        alternative = item.get("alternative", "")
        runnable = item.get("runnable", False)
        if (
            not isinstance(assumptions, list)
            or not isinstance(assumptions_vi, list)
            or any(not isinstance(value, str) or not value.strip() for value in assumptions + assumptions_vi)
            or not isinstance(alternative, str)
            or not isinstance(runnable, bool)
        ):
            raise ContentError(f"Invalid test assumptions, alternative or runnable flag: {item['id']}")
        results.append(
            TestInfo(
                item["id"],
                item["title"],
                item["title_vi"],
                item["family"],
                tuple(assumptions),
                tuple(assumptions_vi),
                alternative,
                item["effect_size"],
                item["effect_size_vi"],
                item["report_template"],
                item["why"],
                item["why_vi"],
                runnable,
            )
        )
    ids = {item.id for item in results}
    if any(item.alternative and item.alternative not in ids for item in results):
        raise ContentError("A test alternative points to an unknown id")
    return tuple(results)


def load_scales() -> dict[str, object]:
    data = _read("scales.json")
    required = ("title", "title_vi", "na", "na_vi")
    for item in data["items"]:
        if any(not isinstance(item.get(key), str) or not item[key].strip() for key in required):
            raise ContentError("A scale is missing its English or Vietnamese label")
        points = item.get("points")
        if not isinstance(points, dict) or set(points) != {"5", "7"}:
            raise ContentError(f"A scale needs 5-point and 7-point anchors: {item['id']}")
        for value in ("5", "7"):
            entry = points[value]
            if not isinstance(entry, dict):
                raise ContentError(f"Scale anchors are malformed: {item['id']}")
            labels = entry.get("labels")
            labels_vi = entry.get("labels_vi")
            if (
                not isinstance(labels, list)
                or not isinstance(labels_vi, list)
                or len(labels) != int(value)
                or len(labels_vi) != int(value)
                or any(not isinstance(label, str) or not label.strip() for label in labels + labels_vi)
            ):
                raise ContentError(f"Scale anchors need {value} English and Vietnamese labels: {item['id']}")
    return {item["id"]: item for item in data["items"]}


@lru_cache(maxsize=1)
def load_approaches() -> tuple[dict[str, object], ...]:
    rows = _read("approaches.json")["items"]
    required = (
        "id",
        "title",
        "title_vi",
        "fits_when",
        "fits_when_vi",
        "data",
        "data_vi",
        "sample",
        "sample_vi",
        "outputs",
        "outputs_vi",
    )
    if any(
        any(not isinstance(row.get(key), str) or not row[key].strip() for key in required)
        or any(
            not isinstance(row.get(key), list)
            or any(not isinstance(x, str) or not x.strip() for x in row[key])
            for key in ("steps", "steps_vi", "mistakes", "mistakes_vi", "key_sources")
        )
        for row in rows
    ):
        raise ContentError("An approach is missing English or Vietnamese content")
    return tuple(rows)


@lru_cache(maxsize=1)
def load_mixed() -> tuple[dict[str, object], ...]:
    rows = _read("mixed.json")["items"]
    required = (
        "title",
        "title_vi",
        "when",
        "when_vi",
        "sequence",
        "sequence_vi",
        "integration_point",
        "integration_point_vi",
        "watch_out",
        "watch_out_vi",
    )
    if any(
        any(not isinstance(row.get(key), str) or not row[key].strip() for key in required) for row in rows
    ):
        raise ContentError("A mixed design is missing English or Vietnamese content")
    return tuple(rows)


def load_interview_bank() -> dict[str, object]:
    try:
        data = json.loads((ROOT / "interview_bank.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContentError("Cannot read interview question bank") from exc
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ContentError("Invalid interview question bank envelope")
    purposes = data.get("purposes")
    if not isinstance(purposes, dict) or any(
        not isinstance(purpose, dict)
        or any(section not in purpose for section in ("opening", "main", "probe", "closing"))
        for purpose in purposes.values()
    ):
        raise ContentError("Interview bank sections are incomplete")
    for purpose in purposes.values():
        for questions in purpose.values():
            if any(not isinstance(q.get("en"), str) or not isinstance(q.get("vi"), str) for q in questions):
                raise ContentError("Interview bank question needs English and Vietnamese text")
    return data


@lru_cache(maxsize=1)
def load_planner() -> dict[str, object]:
    data = _read("planner.json")
    known_approaches = {"quantitative", "qualitative", "mixed"}
    known_auto = {
        "approach_chosen",
        "design_chosen",
        "test_chosen",
        "power_done",
        "analysis_run",
        "survey_built",
        "reliability_checked",
        "qual_approach_chosen",
        "guide_built",
        "transcripts_anonymised",
        "codebook_built",
        "segments_coded",
        "themes_defined",
        "agreement_checked",
        "trust_planned",
        "journal_started",
        "mixed_design_chosen",
        "joint_display_started",
    }
    known_tools = {
        "chooser",
        "tests",
        "power",
        "analysis",
        "survey",
        "mixed",
        "planner",
        "approaches",
        "interview",
        "transcripts",
        "coding",
        "agreement",
        "trust",
    }
    for item in data["items"]:
        if (
            not isinstance(item.get("approaches"), list)
            or not item["approaches"]
            or any(approach not in known_approaches for approach in item["approaches"])
            or any(
                not isinstance(item.get(key), str) or not item[key].strip()
                for key in ("section", "section_vi", "hint", "hint_vi")
            )
        ):
            raise ContentError("A planner item is missing valid bilingual content")
        if item.get("auto") is not None and item["auto"] not in known_auto:
            raise ContentError("A planner item refers to an unknown automatic rule")
        if item.get("tool") is not None and item["tool"] not in known_tools:
            raise ContentError("A planner item refers to an unknown tool")
    trust = data.get("trust", [])
    if not isinstance(trust, list):
        raise ContentError("Planner trust strategies must be a list")
    for strategy in trust:
        if (
            not isinstance(strategy, dict)
            or any(
                not isinstance(strategy.get(key), str) or not strategy[key].strip()
                for key in ("id", "criterion", "criterion_vi", "label", "label_vi", "hint", "hint_vi")
            )
            or strategy.get("criterion")
            not in {"credibility", "transferability", "dependability", "confirmability"}
            or strategy.get("auto") is not None
            and strategy["auto"] not in known_auto
        ):
            raise ContentError("A trust strategy is missing bilingual text or a valid rule")
    return data
