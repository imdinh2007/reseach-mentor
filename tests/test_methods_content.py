from mentor.methods.content import (
    load_approaches,
    load_designs,
    load_interview_bank,
    load_mixed,
    load_planner,
    load_scales,
    load_tests,
)


def test_authored_content_loads_and_links_are_valid():
    designs = load_designs()
    tests = load_tests()
    scales = load_scales()
    ids = {item.id for item in tests}
    assert len(designs) >= 14
    assert len(tests) == 20
    assert len(scales) == 5
    assert all(not item.alternative or item.alternative in ids for item in tests)
    assert all(item.title and item.title_vi and item.fits_when_vi for item in designs)
    assert all(1 <= len(item.why.split()) <= 25 for item in tests)
    assert all(2 <= len(item.assumptions) <= 4 for item in tests)
    assert all(len(item.assumptions_vi) == len(item.assumptions) for item in tests)
    assert all(item.effect_size_vi and item.effect_size for item in tests)
    assert all(
        "Đáp ứng giả định thiết kế và phân phối phù hợp" not in assumption
        for item in tests
        for assumption in item.assumptions_vi
    )
    assert all(item.report_template and "[" in item.report_template for item in tests)
    assert all("“" not in item.effect_size and "’" not in item.effect_size for item in tests)
    assert all(item.sample_guide and item.sample_guide_vi for item in designs)
    explanatory = next(item for item in designs if item.id == "explanatory_sequential")
    assert len(explanatory.aims) == len(set(explanatory.aims))


def test_new_qualitative_content_has_unique_ids_and_bilingual_fields():
    approaches = load_approaches()
    mixed = load_mixed()
    planner = load_planner()
    bank = load_interview_bank()
    assert len({item["id"] for item in approaches}) == 7
    assert len({item["id"] for item in mixed}) == 4
    assert all(
        item["title"] and item["title_vi"] and item["sample"] and item["sample_vi"] for item in approaches
    )
    assert all(
        item["when"] and item["when_vi"] and item["sequence"] and item["sequence_vi"] for item in mixed
    )
    assert all(item["hint"] and item["hint_vi"] for item in planner["items"])
    assert all(strategy["label"] and strategy["label_vi"] for strategy in planner["trust"])
    assert len(bank["purposes"]) == 6


def test_qualitative_approach_guidance_has_specific_bilingual_fields_and_mistakes():
    import re

    for approach in load_approaches():
        for field in ("fits_when", "data", "sample", "outputs"):
            for suffix in ("", "_vi"):
                sentences = re.split(r"(?<=[.!?])\s+", approach[field + suffix])
                assert 2 <= len(sentences) <= 3, (approach["id"], field, suffix)
        assert 3 <= len(approach["mistakes"]) <= 4
        assert len(approach["steps"]) == len(approach["steps_vi"])
        assert all(not step.endswith(".") for step in approach["steps"] + approach["steps_vi"])


def test_planner_sections_have_three_to_five_items_for_each_approach():
    from collections import Counter

    items = load_planner()["items"]
    for approach in ("quantitative", "qualitative", "mixed"):
        sections = Counter(item["section"] for item in items if approach in item.get("approaches", []))
        assert sections and all(3 <= count <= 5 for count in sections.values())
