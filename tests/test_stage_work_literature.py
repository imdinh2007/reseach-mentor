import json
from pathlib import Path

import pytest

from mentor.models import STAGES_HARD_LIMITS, Project
from mentor.stages_work.alignment import alignment_status
from mentor.stages_work.checklist import auto_done
from mentor.stages_work.content import (
    load_alignment_rules,
    load_databases,
    load_paper_types,
    load_review_structures,
    load_workspace,
)
from mentor.stages_work.literature import (
    matrix_csv,
    matrix_markdown,
    matrix_ris,
    prisma_checks,
    prisma_markdown,
    search_log_markdown,
    theme_map,
)
from mentor.stages_work.model import clean_stage_work
from mentor.stages_work.outline import (
    effective_budget_source,
    outline_issues,
    outline_markdown,
    section_lookup,
    shares_from_structures,
    word_budget,
)


def test_content_rules_and_workspace_auto_ids_validate():
    assert [x["id"] for x in load_databases()] == [
        "google_scholar",
        "openalex",
        "semantic_scholar",
        "core",
        "doaj",
        "arxiv",
        "europepmc",
        "pubmed",
        "scopus",
        "wos",
    ]
    assert len(load_review_structures()) == 4
    assert len(load_alignment_rules()) == 14
    assert len(load_paper_types()) == 6
    rules = {row.get("auto") for item in load_workspace().values() for row in item["produce"]}
    assert {
        "search_strategy_set",
        "matrix_ready",
        "sources_checked",
        "themes_mapped",
        "design_aligned",
        "claims_linked",
    } <= rules


def test_zero_counts_survive_search_log_and_prisma_exports():
    assert "| Scopus | 2025\\-01\\-01 | 0 |" in search_log_markdown(
        {"search_log": [{"database": "scopus", "date": "2025-01-01", "results": 0}]},
        load_databases(),
    )
    assert "- Databases: 0" in prisma_markdown({"databases": 0})


def test_unicode_year_clears_only_that_field_and_keeps_source():
    cleaned = clean_stage_work(
        {"literature_review": {"sources": [{"id": "s", "title": "Kept", "year": "²²²²"}]}},
        STAGES_HARD_LIMITS,
    )
    source = cleaned["literature_review"]["sources"][0]
    assert source["id"] == "s" and source["title"] == "Kept" and source["year"] == ""


def test_raw_paper_type_json_roles_match_loader_share_calculation():
    raw = json.loads((Path(__file__).parents[1] / "data/stages/paper_types.json").read_text())
    raw_type = next(x for x in raw if x["id"] == "empirical_imrad")
    loaded_type = next(x for x in load_paper_types() if x["id"] == "empirical_imrad")
    assert raw_type["sections"] == loaded_type["sections"]
    structure = [{"level": "full", "sections": [{"role": "background", "words": 100}]}]
    assert shares_from_structures(raw_type["sections"], structure) == shares_from_structures(
        loaded_type["sections"], structure
    )


def test_budget_source_availability_transition_and_section_lookup_scope():
    saved = "references"
    assert [effective_budget_source(saved, available) for available in (False, True, False)] == [
        "guide", "references", "guide"
    ]
    types = load_paper_types()
    methods = section_lookup(types, "empirical_imrad")["methods"]
    scoping_methods = section_lookup(types, "scoping_review")["methods"]
    assert any("screening" in move["text"].casefold() for move in scoping_methods["moves"])
    assert not any("screening" in move["text"].casefold() for move in methods["moves"])
    assert section_lookup(types, "unknown") == {}


def test_prisma_empty_reasons_and_unset_reason_count_round_trip():
    for reasons in ([], [{"id": "r", "reason": "Not relevant", "n": None}]):
        raw = {"literature_review": {"prisma": {"assessed": 3, "reports": 1, "reasons": reasons}}}
        cleaned = clean_stage_work(raw, STAGES_HARD_LIMITS)
        project = Project.new("Test")
        project.stage_work = cleaned
        round_trip = Project.from_dict(project.to_dict()).stage_work
        counts = round_trip["literature_review"]["prisma"]
        assert counts["reasons"] == reasons
        assert "reports_mismatch" not in {x["id"] for x in prisma_checks(counts)}


def test_matrix_exports_escape_values_and_ris_sanitizes_fields():
    sources = [
        {
            "id": "a",
            "authors": "Ada One; Bob Two; et al.",
            "year": "2024",
            "title": "A | title\n=cmd",
            "doi": "10.x/y",
            "url": "javascript:alert(1)",
            "venue": "Journal",
            "checked": False,
            "method": "survey",
            "sample": "n=3",
            "finding": "works",
            "limitation": "small",
            "cells": {"t": "line\none"},
        }
    ]
    themes = [{"id": "t", "name": "Theme"}]
    csv_text = matrix_csv(sources, themes)
    sources[0]["finding"] = "=cmd"
    csv_text = matrix_csv(sources, themes)
    assert "'=cmd" in csv_text and "Theme" in csv_text
    md = matrix_markdown(sources, themes)
    assert "not yet checked" in md and "A \\| title =cmd" in md and "line one" in md
    ris = matrix_ris(sources)
    assert "TY  - JOUR" in ris and "AU  - Ada One" in ris and "AU  - Bob Two" in ris
    assert "AU  - et al." not in ris and "UR  - " not in ris
    assert "TI  - A | title =cmd" in ris


def test_theme_coverage_and_prisma_consistency_checks():
    themes = [{"id": "x", "name": "X"}, {"id": "y", "name": "Y"}]
    sources = [
        {
            "id": "a",
            "authors": "A",
            "year": "2020",
            "title": "One",
            "checked": True,
            "cells": {"x": "covered"},
        },
        {"id": "b", "authors": "B", "year": "2021", "title": "Two", "cells": {"x": "covered"}},
        {"id": "c", "title": "Three", "cells": {}},
    ]
    coverage = theme_map(sources, themes, 2)
    assert coverage["themes"][0]["count"] == 2 and coverage["themes"][0]["checked"] == 1
    assert coverage["themes"][1]["few"] and coverage["unmapped"] == ["Three"]
    good = {
        "databases": 100,
        "registers": 0,
        "duplicates": 10,
        "automation": 0,
        "other_removed": 0,
        "screened": 90,
        "screen_excluded": 20,
        "sought": 70,
        "not_retrieved": 5,
        "assessed": 65,
        "reasons": [{"reason": "wrong population", "n": 10}],
        "reports": 55,
        "studies": 50,
    }
    assert prisma_checks(good) == []
    assert (
        prisma_checks(
            {
                "screened": 4,
                "databases": 5,
                "registers": 0,
                "duplicates": 0,
                "automation": 0,
                "other_removed": 0,
            }
        )[0]["id"]
        == "screened_mismatch"
    )
    assert (
        prisma_checks({"databases": 1, "registers": 0, "duplicates": 2, "automation": 0, "other_removed": 0})[
            0
        ]["id"]
        == "removed_too_many"
    )
    assert prisma_checks({"screened": 1, "screen_excluded": 2}) == [
        {"id": "excluded_too_many", "expected": 1}
    ]
    assert prisma_checks({"screened": 3, "screen_excluded": 1, "sought": 1})[0]["id"] == "sought_mismatch"
    assert prisma_checks({"sought": 1, "not_retrieved": 2})[0]["id"] == "not_retrieved_too_many"
    assert prisma_checks({"sought": 3, "not_retrieved": 1, "assessed": 1})[0]["id"] == "assessed_mismatch"
    assert prisma_checks({"assessed": 1, "reasons": [{"n": 2}]})[0]["id"] == "reasons_too_many"
    assert prisma_checks({"assessed": 3, "reasons": [{"n": 1}], "reports": 3})[0]["id"] == "reports_mismatch"
    assert prisma_checks({"studies": 2, "reports": 1})[0]["id"] == "studies_gt_reports"
    assert prisma_checks({"screened": 1}) == []
    assert "PRISMA" in prisma_markdown(good)


def test_search_log_export_escapes_text_and_queries():
    db = load_databases()
    value = {
        "databases": ["scopus"],
        "from_year": 2020,
        "to_year": 2025,
        "inclusion": ["peer-reviewed | English"],
        "exclusion": ["opinion pieces"],
        "search_log": [
            {"database": "scopus", "date": "2025-01-02", "query": "TITLE(``` OR x)", "results": 7}
        ],
    }
    text = search_log_markdown(value, db)
    assert "methods section" in text and "\\|" in text and "''' OR x" in text and "2025\\-01\\-02" in text


def test_stage3_stage5_round_trip_caps_and_garbage_drop():
    raw = {
        "literature_review": {
            "themes": [{"id": "t", "name": "Care"}],
            "sources": [
                {
                    "id": "s",
                    "title": "Paper",
                    "authors": "A",
                    "doi": "x",
                    "origin": "search",
                    "checked": True,
                    "cells": {"t": "map"},
                }
            ],
            "databases": ["scopus", "bad"],
            "search_log": [
                {
                    "id": "l",
                    "database": "scopus",
                    "date": "2025-01-01",
                    "query": "q",
                    "filters": "",
                    "results": 1,
                },
                {"database": "nope", "date": "bad", "query": 3},
            ],
            "prisma": {"databases": True, "screened": -1, "reasons": [{"reason": "wrong", "n": False}]},
        },
        "outline": {
            "paper_type": "empirical_imrad",
            "word_limit": 9000,
            "sections": [
                {
                    "id": "sec",
                    "type_section_id": "introduction",
                    "heading": "Intro",
                    "target_words": 100,
                    "claims": [
                        {"id": "c", "text": "Claim", "sources": ["s", "gone"]},
                        {"text": "x" * 2000, "sources": []},
                    ],
                    "figures": [{"id": "f", "kind": "table", "caption": "Table"}],
                }
            ],
        },
    }
    cleaned = clean_stage_work(raw, STAGES_HARD_LIMITS)
    assert cleaned["literature_review"]["databases"] == ["scopus"]
    assert len(cleaned["literature_review"]["search_log"]) == 1
    assert "databases" not in cleaned["literature_review"].get("prisma", {}) and "screened" not in cleaned[
        "literature_review"
    ].get("prisma", {})
    assert cleaned["outline"]["sections"][0]["claims"][0]["sources"] == ["s"]
    assert len(cleaned["outline"]["sections"][0]["claims"]) == 1
    project = Project.new("Test")
    project.stage_work = cleaned
    assert Project.from_dict(project.to_dict()).stage_work == cleaned


def test_alignment_rules_missing_matching_order_and_no_conflict():
    rules = load_alignment_rules()
    assert alignment_status(None, None, "", "", rules) == {"missing": ["rq", "approach"], "results": []}
    assert alignment_status("causal_effect", "quantitative", "correlational", "", rules)["results"][0] == {
        "id": "causal_observational",
        "level": "warning",
    }
    assert alignment_status("descriptive", "quantitative", "randomised_experiment", "", rules)["results"] == [
        {"id": "descriptive_experiment", "level": "info"}
    ]
    assert alignment_status("experience", "mixed", "", "convergent", rules)["results"] == [
        {"id": "experience_ok", "level": "ok"}
    ]
    assert {
        x["id"]
        for x in alignment_status("causal_effect", "quantitative", "randomised_experiment", "", rules)[
            "results"
        ]
    } == {"causal_experiment_ok"}
    assert alignment_status("descriptive", "qualitative", "", "", [])["results"] == [
        {"id": "no_conflict", "level": "ok"}
    ]
    for rule in rules:
        approach = rule.get("approaches", ["quantitative"])[0]
        rq_type = rule["rq_types"][0]
        if rq_type == "all":
            rq_type = "descriptive"
        design = rule.get("designs", [""])[0]
        matched = alignment_status(
            rq_type,
            approach,
            design if approach != "mixed" else "",
            design if approach == "mixed" else "",
            [rule],
        )
        assert rule["id"] in {x["id"] for x in matched["results"]}


def test_word_shares_budget_outline_checks_export_and_auto_rules():
    typ = load_paper_types()[0]
    sections = typ["sections"]
    shares = {x["id"]: x["share"] for x in sections}
    order = [x["id"] for x in sections]
    assert list(word_budget(8000, shares, order).values()) == [1200, 2000, 2400, 2000, 400]
    assert list(word_budget(7001, shares, order).values()) == [1050, 1750, 2101, 1750, 350]
    assert sum(word_budget(9999, shares, order).values()) == 9999 and word_budget(0, shares, order) == {}
    assert shares_from_structures(sections, [{"level": "abstract", "sections": []}]) is None
    mapped = shares_from_structures(
        sections,
        [
            {
                "level": "full",
                "sections": [
                    {"role": "introduction", "words": 100},
                    {"role": "methods", "words": 200},
                    {"role": "results", "words": 300},
                    {"role": "discussion", "words": 200},
                ],
            }
        ],
    )
    assert mapped and round(sum(mapped.values())) == 100
    averaged = shares_from_structures(
        sections,
        [
            {
                "level": "full",
                "sections": [
                    {"role": "introduction", "words": 100},
                    {"role": "methods", "words": 100},
                ],
            },
            {"level": "full", "sections": [{"role": "methods", "words": 100}]},
        ],
    )
    assert averaged and round(sum(averaged.values())) == 100
    assert averaged["methods"] > averaged["introduction"]
    issues = outline_issues(
        [
            {
                "id": "a",
                "type_section_id": "introduction",
                "heading": "Intro",
                "target_words": 6,
                    "claims": [{"id": "c", "text": "A claim", "sources": ["gone"]}],
            },
            {"id": "b", "heading": "Intro", "target_words": 6, "claims": []},
        ],
        [typ],
        {"real"},
        10,
    )
    assert {x["id"] for x in issues} == {"unlinked_claim", "duplicate_heading", "over_budget", "no_claims"}
    p = Project.new("T")
    p.stage_work = {
        "outline": {
            "paper_type": "empirical_imrad",
            "word_limit": 1,
            "sections": [
                {
                    "heading": "Intro",
                    "target_words": 1,
                    "claims": [{"text": "Claim"}],
                    "figures": [{"kind": "table", "caption": "Rows"}],
                }
            ],
        },
        "topic_gap": {"focused_topic": "Topic"},
    }
    exported = outline_markdown(p)
    assert "# Topic" in exported and "Claim" in exported and "Table: Rows" in exported
    p.stage_work["topic_gap"] = {
        "concepts": [{"main": "care"}, {"main": "health"}],
        "focused_topic": "A focused topic",
    }
    p.stage_work["literature_review"] = {
        "databases": ["scopus"],
        "inclusion": [{"text": "English"}],
        "exclusion": [{"text": "Reviews"}],
        "sources": [{"finding": "f"} for _ in range(5)],
        "themes": [{"id": "a"}, {"id": "b"}],
    }
    assert (
        auto_done("search_strategy_set", p)
        and auto_done("matrix_ready", p)
        and auto_done("sources_checked", p) is False
    )


def test_prisma_partial_count_fields_never_run_incomplete_rules():
    rule_inputs = {
        "screened_mismatch": [
            "databases", "registers", "duplicates", "automation", "other_removed", "screened"
        ],
        "removed_too_many": ["databases", "registers", "duplicates", "automation", "other_removed"],
        "excluded_too_many": ["screened", "screen_excluded"],
        "sought_mismatch": ["screened", "screen_excluded", "sought"],
        "not_retrieved_too_many": ["sought", "not_retrieved"],
        "assessed_mismatch": ["sought", "not_retrieved", "assessed"],
        "reasons_too_many": ["assessed", "reasons"],
        "reports_mismatch": ["assessed", "reports", "reasons"],
        "studies_gt_reports": ["studies", "reports"],
    }
    for rule, needed in rule_inputs.items():
        base = {key: 1 for key in needed if key != "reasons"}
        if "reasons" in needed:
            base["reasons"] = [{"n": 1}]
        for field in needed:
            partial = {**base, field: None}
            assert rule not in {issue["id"] for issue in prisma_checks(partial)}
        if "reasons" in needed:
            partial_reason = {**base, "reasons": [{"n": None}]}
            assert rule not in {issue["id"] for issue in prisma_checks(partial_reason)}
    assert "reports_mismatch" not in {
        issue["id"] for issue in prisma_checks({"assessed": 3, "reports": 3})
    }


def test_malformed_stage3_and_stage5_values_are_dropped_per_field_not_fatal():
    garbage = [[], {}, None, True, 3.14, "x" * 5000]
    source = {
        "id": "keep-source",
        "title": "A usable title",
        "year": "2024 ",
        "origin": [],
        "authors": {},
        "venue": None,
        "doi": garbage[0],
        "url": "u" * 5000,
        "method": garbage[1],
        "sample": garbage[2],
        "finding": garbage[3],
        "limitation": garbage[4],
        "cells": {"theme": garbage[5]},
    }
    raw = {
        "literature_review": {
            "themes": [{"id": "theme", "name": "theme"}],
            "sources": [source],
            "databases": garbage,
            "review_structure": garbage[0],
            "search_log": [{"id": "bad", "database": {}, "date": "2024-01-01", "query": "q", "results": 1}],
        },
        "outline": {
            "paper_type": garbage[0],
            "budget_source": {},
            "sections": [{
                "id": "keep-section", "heading": "Valid heading", "type_section_id": [],
                "target_words": [],
                "claims": [{"id": "c", "text": "valid", "sources": garbage}],
                "figures": [{"id": "f", "kind": [], "caption": "caption"}],
            }],
        },
    }
    cleaned = clean_stage_work(raw, STAGES_HARD_LIMITS)
    loaded_source = cleaned["literature_review"]["sources"][0]
    assert loaded_source["title"] == "A usable title" and loaded_source["year"] == ""
    assert loaded_source["authors"] == loaded_source["doi"] == loaded_source["finding"] == ""
    assert loaded_source["origin"] == "manual" and loaded_source["url"] == ""
    loaded_section = cleaned["outline"]["sections"][0]
    assert loaded_section["heading"] == "Valid heading" and loaded_section["target_words"] == 0
    assert loaded_section["type_section_id"] == "" and loaded_section.get("figures", []) == []
    assert loaded_section["claims"][0]["sources"] == []


def test_narrative_and_conceptual_background_roles_do_not_expand_into_introduction():
    for type_id in ("narrative_review", "conceptual"):
        sections = next(x["sections"] for x in load_paper_types() if x["id"] == type_id)
        roles = "literature review" if type_id == "narrative_review" else "background"
        shares = shares_from_structures(
            sections,
            [{"level": "full", "sections": [{"role": roles, "words": 100}]}],
        )
        assert shares is not None
        intro = next(x["id"] for x in sections if x["id"] == "introduction")
        body = next(
            x["id"]
            for x in sections
            if x["id"] != "introduction" and x["id"] not in {"conclusion", "discussion"}
        )
        assert shares[body] > shares[intro]


def test_paper_type_move_copy_is_distinct_and_localized():
    for paper_type in load_paper_types():
        counts = {}
        for section in paper_type["sections"]:
            en = [move["text"] for move in section["moves"]]
            vi = [move["text_vi"] for move in section["moves"]]
            assert len(en) == len(set(en))
            assert len(vi) == len(set(vi))
            assert all(move.strip() for move in en + vi)
            for move in en:
                counts.setdefault(move, set()).add(section["id"])
        assert all(len(section_ids) <= 2 for section_ids in counts.values())


def test_untrusted_outline_markdown_title_is_escaped():
    project = Project.new("[x](javascript:alert(1)) ![i](http://e/x.png)")
    project.stage_work["outline"] = {"sections": []}
    output = outline_markdown(project)
    assert "\\[x\\]\\(javascript:alert\\(1\\)\\)" in output
    assert "![i]" not in output


def test_alignment_and_section_id_duplicate_content_fixtures_are_rejected(tmp_path, monkeypatch):
    import json

    from mentor.stages_work import content

    original_root = content.ROOT
    rules = json.loads((original_root / "alignment_rules.json").read_text(encoding="utf-8"))
    rules.append(dict(rules[0]))
    (tmp_path / "alignment_rules.json").write_text(json.dumps(rules), encoding="utf-8")
    monkeypatch.setattr(content, "ROOT", tmp_path)
    content.load_alignment_rules.cache_clear()
    try:
        with pytest.raises(ValueError, match="unique"):
            content.load_alignment_rules()
    finally:
        content.load_alignment_rules.cache_clear()

    types = json.loads((original_root / "paper_types.json").read_text(encoding="utf-8"))
    (tmp_path / "paper_types.json").write_text(json.dumps(types), encoding="utf-8")
    types[0]["sections"][1]["id"] = types[0]["sections"][0]["id"]
    (tmp_path / "paper_types.json").write_text(json.dumps(types), encoding="utf-8")
    content.load_paper_types.cache_clear()
    try:
        with pytest.raises(ValueError, match="shares"):
            content.load_paper_types()
    finally:
        content.load_paper_types.cache_clear()


def test_every_new_auto_rule_has_true_and_false_cases():
    project = Project.new("Test")
    sources = [
        {"id": f"s{i}", "finding": "finding", "checked": True, "cells": {"a": "x", "b": "y"}}
        for i in range(5)
    ]
    project.stage_work = {
        "topic_gap": {"concepts": [{"main": "care"}, {"main": "health"}]},
        "literature_review": {
            "databases": ["scopus"], "inclusion": [{"text": "adults"}], "exclusion": [{"text": "reviews"}],
            "sources": sources, "themes": [{"id": "a"}, {"id": "b"}],
        },
        "research_questions": {"main_rq_type": "relational"},
        "outline": {
            "paper_type": "empirical_imrad", "word_limit": 1000,
            "sections": [
                {"heading": "Intro", "type_section_id": "introduction", "target_words": 100,
                 "claims": [{"text": "claim", "sources": ["s0"]}]},
                {"heading": "Methods", "type_section_id": "methods", "target_words": 100,
                 "claims": [{"text": "claim", "sources": []}]},
                {"heading": "Results", "type_section_id": "results", "target_words": 100,
                 "claims": [{"text": "claim", "sources": []}]},
            ],
        },
    }
    project.methods.approach = "quantitative"
    project.methods.design_id = "correlational"
    project.methods.test_id = "pearson_correlation"
    new_rules = [
        "search_strategy_set", "matrix_ready", "sources_checked", "themes_mapped",
        "approach_chosen", "design_chosen", "analysis_planned", "design_aligned",
        "paper_type_set", "outline_sections", "word_budget_set", "claims_linked",
    ]
    for rule in new_rules:
        assert auto_done(rule, project), rule
        broken = Project.from_dict(project.to_dict())
        broken.stage_work["literature_review"]["sources"] = []
        broken.stage_work["literature_review"]["themes"] = []
        broken.stage_work["literature_review"]["databases"] = []
        broken.stage_work["literature_review"]["inclusion"] = []
        broken.stage_work["literature_review"]["exclusion"] = []
        broken.stage_work["outline"]["sections"] = []
        broken.stage_work["outline"]["paper_type"] = "invalid"
        broken.methods.approach = ""
        broken.methods.design_id = ""
        broken.methods.test_id = ""
        assert not auto_done(rule, broken), rule
    project.stage_work["literature_review"]["inclusion"] = [{"text": " "}]
    project.stage_work["literature_review"]["exclusion"] = [None, {"text": ""}]
    assert not auto_done("search_strategy_set", project)


def test_source_import_caps_reject_without_adding_and_scoping_guideline_url_is_live(monkeypatch):
    from types import SimpleNamespace

    import mentor.ui.stage_work.literature_review as ui
    from mentor.config import load_config

    project = Project.new("Test")
    fake_streamlit = SimpleNamespace(session_state={})
    monkeypatch.setattr(ui, "st", fake_streamlit)
    cfg = load_config()
    ui._add_source(project, cfg, {"title": "T" * (cfg.stages.slot_chars + 1)})
    assert "sources" not in project.stage_work.get("literature_review", {})
    assert fake_streamlit.session_state["sw-literature-cap"] is True
    scoped = next(x["guideline"] for x in load_paper_types() if x["id"] == "scoping_review")
    assert scoped["url"] == "https://www.prisma-statement.org/scoping"
