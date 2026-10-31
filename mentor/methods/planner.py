"""Methods section planning helpers; outputs are fill-in outlines, never student prose."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "data" / "methods"
SECTION_ORDER = (
    "Design and rationale",
    "Participants and sampling",
    "Instruments and reliability",
    "Procedure",
    "Analysis",
    "Ethics and consent",
    "Positionality and trustworthiness",
    "Integration",
)
GUIDELINES = {
    "consort": ("CONSORT", "https://www.consort-spirit.org/"),
    "strobe": ("STROBE", "https://www.strobe-statement.org/"),
    "coreq": ("COREQ", "https://www.equator-network.org/reporting-guidelines/coreq/"),
    "srqr": ("SRQR", "https://www.equator-network.org/reporting-guidelines/srqr/"),
    "gramms": (
        "GRAMMS",
        "https://www.equator-network.org/reporting-guidelines/the-quality-of-mixed-methods-studies-in-health-services-research/",
    ),
    "equator": ("EQUATOR Network", "https://www.equator-network.org/"),
}


@lru_cache(maxsize=1)
def _data():
    return json.loads((ROOT / "planner.json").read_text(encoding="utf-8"))


def planner_items(approach: str, content=None):
    if content is None:
        from mentor.methods.content import load_planner

        data = load_planner()
    else:
        data = content
    rows = data.get("items", [])
    return [row for row in rows if approach in row.get("approaches", [])]


def grouped_planner_items(items):
    """Group items in their first-seen canonical section order."""
    groups = {}
    order = []
    for item in items:
        section = item["section"]
        if section not in groups:
            groups[section] = []
            order.append(section)
        groups[section].append(item)
    canonical = [section for section in SECTION_ORDER if section in groups]
    canonical.extend(section for section in order if section not in SECTION_ORDER)
    return [(section, groups[section]) for section in canonical]


def auto_status(plan) -> dict[str, bool]:
    power = getattr(plan, "power", [])
    results = getattr(plan, "results", [])
    survey = getattr(plan, "survey", {})
    transcripts = getattr(plan, "transcripts", [])
    codes = getattr(plan, "codebook", [])
    codings = getattr(plan, "codings", [])
    return {
        "approach_chosen": bool(plan.approach),
        "design_chosen": bool(plan.design_id),
        "test_chosen": bool(plan.test_id),
        "power_done": bool(power),
        "analysis_run": bool(results),
        "survey_built": bool(survey.get("items")),
        "reliability_checked": isinstance(survey.get("alpha"), (int, float)),
        "qual_approach_chosen": bool(plan.qual_approach_id),
        "guide_built": bool(plan.interview_guide.get("items")),
        "transcripts_anonymised": bool(transcripts) and all(t.get("checked") for t in transcripts),
        "codebook_built": bool(codes),
        "segments_coded": bool(codings),
        "themes_defined": bool(plan.themes),
        "agreement_checked": bool(plan.agreement),
        "trust_planned": any(value is True for value in plan.trust.values()),
        "journal_started": bool(plan.journal),
        "mixed_design_chosen": bool(plan.mixed_design_id),
        "joint_display_started": any(
            any(str(row.get(k, "")).strip() for k in ("topic", "quant", "qual", "inference"))
            for row in plan.joint_display
        ),
    }


def planner_markdown(approach, items, auto, ticks, language="en", design_id="") -> str:
    vi = language == "vi"
    lines = ["# Đề cương phần phương pháp" if vi else "# Methods section outline", ""]
    for _section, rows in grouped_planner_items(items):
        title = rows[0]["section_vi" if vi else "section"]
        lines += [f"## {title}", ""]
        for item in rows:
            done = auto.get(item.get("auto"), False) if item.get("auto") else ticks.get(item["id"], False)
            hint = item["hint_vi" if vi else "hint"]
            lines.append(f"- [{'x' if done else ' '}] {hint}")
    lines += ["", "## Hướng dẫn báo cáo" if vi else "## Reporting guidelines", ""]
    for key in guidelines_for(approach, design_id):
        name, url = GUIDELINES[key]
        lines.append(f"- [{name}]({url})")
    equator_label = (
        "EQUATOR Network — tìm hướng dẫn phù hợp với thiết kế của bạn"
        if vi
        else "EQUATOR Network — find the guideline for your design"
    )
    lines.append(f"- [{equator_label}]({GUIDELINES['equator'][1]})")
    return "\n".join(lines) + "\n"


def guidelines_for(approach, design_id=""):
    if approach == "mixed":
        return ["gramms"]
    if approach == "qualitative":
        return ["coreq", "srqr"] if design_id == "interview_study" else ["srqr"]
    if design_id == "randomised_experiment":
        return ["consort"]
    if design_id in {"cross_sectional", "correlational", "longitudinal_panel"}:
        return ["strobe"]
    return ["consort", "strobe"]
