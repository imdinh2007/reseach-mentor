from mentor.methods.planner import (
    GUIDELINES,
    auto_status,
    grouped_planner_items,
    guidelines_for,
    planner_items,
    planner_markdown,
)
from mentor.models import MethodsPlan


def test_planner_items_and_guideline_links():
    assert planner_items("quantitative")
    assert any(item["id"].endswith("_integration") for item in planner_items("mixed"))
    assert any(item["id"].endswith("_positionality") for item in planner_items("qualitative"))
    assert GUIDELINES == {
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
    assert guidelines_for("quantitative", "randomised_experiment") == ["consort"]
    assert guidelines_for("quantitative", "cross_sectional") == ["strobe"]
    assert guidelines_for("qualitative", "interview_study") == ["coreq", "srqr"]
    assert guidelines_for("mixed", "embedded") == ["gramms"]


def test_every_auto_rule_derives_from_saved_methods_state():
    empty = MethodsPlan()
    status = auto_status(empty)
    assert not any(status.values())
    full = MethodsPlan(
        approach="quantitative",
        design_id="cross_sectional",
        test_id="independent_t",
        power=[{"n": 20}],
        results=[{"test_id": "independent_t"}],
        survey={"items": [{"text": "x"}], "alpha": 0.8},
        qual_approach_id="ipa",
        interview_guide={"items": [{"text": "question"}]},
        transcripts=[{"id": "t", "checked": True}],
        codebook=[{"id": "c"}],
        codings=[{"transcript_id": "t", "segment": 0, "code_ids": ["c"]}],
        themes=[{"id": "h"}],
        agreement={"n": 3},
        trust={"credibility": True},
        journal=[{"date": "2026-10-31", "text": "memo"}],
        mixed_design_id="convergent",
        joint_display=[{"topic": "x"}],
    )
    status = auto_status(full)
    assert all(status.values())


def test_outline_includes_ticks_guidelines_and_fill_in_hints():
    items = planner_items("mixed")
    markdown = planner_markdown("mixed", items, {"joint_display_started": True}, {}, "en")
    assert "[x]" in markdown and "[ ]" in markdown
    assert "https://www.equator-network.org/" in markdown
    assert (
        "https://www.equator-network.org/reporting-guidelines/the-quality-of-mixed-methods-studies-in-health-services-research/"
        in markdown
    )
    assert "Explain why this design" in markdown


def test_every_automatic_rule_is_used_by_a_checklist_item_and_bilingual_hints_are_specific():
    known = set(auto_status(MethodsPlan()))
    used = {
        item["auto"]
        for item in planner_items("quantitative") + planner_items("qualitative") + planner_items("mixed")
        if item.get("auto")
    }
    assert used == known
    assert all(
        item["hint_vi"] != "Hãy mô tả các quyết định và thông tin cần thiết để người đọc hiểu nghiên cứu."
        for item in planner_items("quantitative") + planner_items("qualitative") + planner_items("mixed")
    )


def test_blank_joint_display_does_not_tick_integration_and_vietnamese_outline_heading():
    plan = MethodsPlan(joint_display=[{"topic": "", "quant": "", "qual": "", "inference": ""}])
    assert not auto_status(plan)["joint_display_started"]
    assert "Đề cương phần phương pháp" in planner_markdown(
        "qualitative", planner_items("qualitative"), {}, {}, "vi"
    )


def test_quantitative_outline_has_each_section_once_and_items_under_their_heading():
    items = planner_items("quantitative")
    markdown = planner_markdown("quantitative", items, {}, {})
    lines = markdown.splitlines()
    for _section, rows in grouped_planner_items(items):
        heading = f"## {rows[0]['section']}"
        assert markdown.count(heading) == 1
        start = lines.index(heading)
        end = next(
            (index for index in range(start + 1, len(lines)) if lines[index].startswith("## ")),
            len(lines),
        )
        section_text = "\n".join(lines[start + 1 : end])
        assert all(item["hint"] in section_text for item in rows)


def test_qualitative_sample_adequacy_is_manual_and_instruments_open_interview():
    items = planner_items("qualitative")
    sample = next(item for item in items if item["id"] == "qual_power_sample")
    instruments = next(item for item in items if item["id"] == "qualitative_instruments")
    assert sample.get("auto") is None and sample.get("tool") is None
    assert "information power" in sample["hint"]
    assert instruments["tool"] == "interview"
    assert "interview" in instruments["hint"]
    assert "phỏng vấn" in instruments["hint_vi"].lower()
    assert all(item.get("auto") not in {"power_done", "design_chosen"} for item in items)
    assert all(item.get("tool") != "power" for item in items)
