from mentor.config import load_config
from mentor.models import Project
from mentor.stages_work.checklist import auto_done
from mentor.stages_work.content import load_gap_types, load_rq_examples, load_rq_templates, load_workspace
from mentor.stages_work.context import stage_work_line
from mentor.stages_work.keywords import build_query, simple_query
from mentor.stages_work.questions import (
    build_candidates,
    build_hypotheses,
    check_question,
    question_check_slots,
)
from mentor.stages_work.topic import build_gap_statement, check_gap_statement, check_topic


def test_topic_and_gap_checks_cover_en_vi_and_scope_rules():
    assert {issue.kind for issue in check_topic("education and work", {"population": "", "context": ""})} >= {
        "missing_population",
        "missing_context",
        "too_vague",
    }
    assert "too_many_concepts" in {
        issue.kind
        for issue in check_topic(
            "one, two, three, four among learners in schools today",
            {"population": "learners", "context": "schools"},
        )
    }
    assert "missing_population" in {
        issue.kind
        for issue in check_topic(
            "Khảo sát ảnh hưởng mạng xã hội trong trường học hiện nay",
            {"population": "sinh viên", "context": "trường học"},
        )
    }
    slots = {
        "known": "Prior studies have described reading habits",
        "unknown": "how feedback changes reading scores",
        "context": "adult learners in evening classes",
        "why": "teachers need evidence for lesson planning",
    }
    text = build_gap_statement(slots)
    assert text.startswith("Although ")
    assert check_gap_statement(text, slots) == []
    assert "no_contrast" in {
        i.kind
        for i in check_gap_statement("Studies show results.", {**slots, "known": "same", "unknown": "same"})
    }


def test_keyword_queries_quote_dedupe_and_handle_wildcards():
    concepts = [
        {"main": "climate change", "synonyms": ["global-warming", '"climate change"', "warming*"]},
        {"main": "schools", "synonyms": ["SCHOOLS", "education"]},
        {"main": "", "synonyms": []},
    ]
    assert (
        build_query(concepts, "scopus")
        == 'TITLE-ABS-KEY(("climate change" OR "global-warming" OR warming*) AND (schools OR education))'
    )
    assert build_query(concepts, "wos").startswith('TS=(("climate change"')
    assert (
        build_query(concepts, "openalex")
        == '("climate change" OR "global-warming" OR warming) AND (schools OR education)'
    )
    assert (
        build_query(concepts, "scholar")
        == '("climate change" OR "global-warming" OR warming) (schools OR education)'
    )
    assert build_query([], "scopus") == ""
    assert simple_query(concepts) == "climate change schools"
    assert build_query([{"main": "writing*", "synonyms": ["writing"]}], "openalex") == "writing"
    assert simple_query([{"main": "writing*", "synonyms": []}]) == "writing"
    long_query = build_query([{"main": "x" * 257, "synonyms": []}], "scholar")
    assert len(long_query) > 256


def test_question_checker_candidates_hypotheses_and_content_fixtures():
    assert check_question("Does tutoring improve test scores among students?")
    assert "double" in {
        x.kind for x in check_question("What is the score and how does it vary among students?")
    }
    assert "double" in {x.kind for x in check_question("Kết quả là gì và thay đổi như thế nào ở sinh viên?")}
    assert "no_population" in {x.kind for x in check_question("What is the average test score?")}
    assert "vague_outcome" in {x.kind for x in check_question("What is the effect among students?")}
    assert "value_laden" in {x.kind for x in check_question("Should teachers use tutoring among students?")}
    assert "yes_no" in {x.kind for x in check_question("Liệu chương trình có cải thiện điểm số không?")}
    assert len(load_rq_examples()) == 40
    assert all(not check_question(row["question"]) for row in load_rq_examples())
    load_rq_templates()
    slots = {
        "population": "first-year university students",
        "intervention": "peer tutoring",
        "comparison": "self-study",
        "outcome": "exam scores",
        "exposure": "study time",
        "phenomenon": "online feedback",
        "concept": "peer support",
    }
    frameworks = {
        "descriptive": "peo",
        "comparative": "pico",
        "relational": "peo",
        "causal_effect": "pico",
        "experience": "spider",
        "process": "spider",
        "evaluation": "pico",
    }
    for kind, framework in frameworks.items():
        candidates = build_candidates(kind, framework, slots)
        assert candidates and all(not check_question(question) for question in candidates)
    h1, h0 = build_hypotheses(
        "comparative", "attend tutoring", "study alone", "exam scores", "students", "higher"
    )
    assert "higher exam scores" in h1 and "no difference" in h0


def test_workspace_content_checklist_and_context_line_are_bounded():
    assert len(load_workspace()) == 8
    assert len(load_gap_types()) == 7
    project = Project.new("Test")
    project.stage_work = {
        "topic_gap": {
            "focused_topic": "A focused topic among adult learners in city schools",
            "gap_statement": (
                "Although prior evidence exists, little is known about adult learner scores "
                "in city schools; this matters for teachers."
            ),
            "concepts": [{"main": "adult learners"}, {"main": "school support"}],
            "gap_notes": [{}, {}, {}],
            "ideas": [{"angle": "keep this private"}],
            "notes": "must not leak",
            "ticks": {"x": True},
        },
        "research_questions": {
            "main_rq": "What is the relationship between study time and scores among adult learners?",
            "sub_rqs": ["Which supports are used by adult learners in city schools?"],
        },
        "outline": {"paper_type": "empirical_imrad", "sections": [{"heading": "Background"}]},
    }
    cfg = load_config()
    line = stage_work_line(project, cfg)
    assert (
        len(line) <= 600
        and "Focused topic:" in line
        and "main RQ:" in line
        and "paper type: Empirical IMRaD" in line
    )
    assert "outline: Background" in line
    assert "private" not in line and "notes" not in line and "must not leak" not in line
    project.stage_work["outline"] = {
        "paper_type": "empirical_imrad",
        "sections": [{"heading": "A" * 180, "claims": [{"text": "claim secret"}]}],
        "word_limit": 9000,
    }
    project.stage_work["literature_review"] = {
        "sources": [{"finding": "matrix secret", "cells": {"t": "cell secret"}}],
        "inclusion": ["criterion secret"],
    }
    line = stage_work_line(project, cfg)
    assert len(line) <= 600 and "paper type: Empirical IMRaD" in line and "outline: " + "A" * 100 in line
    assert "claim secret" not in line and "matrix secret" not in line and "criterion secret" not in line
    project.stage_work["research_questions"]["sub_rqs"] = [
        {"id": "sub-1", "text": "Which feedback sources do adult learners use?"}
    ]
    restored = Project.from_dict(project.to_dict())
    assert "Which feedback sources do adult learners use?" in stage_work_line(restored, cfg)
    assert auto_done("keywords_ready", project) and auto_done("papers_noted", project)


def test_checker_uses_unicode_whole_words_and_phrases_and_empty_inputs_are_quiet():
    from mentor.stages_work.topic import _has_term

    assert not _has_term("moderate", "rate")
    assert not _has_term("because", "use")
    assert not _has_term("sometimes", "time")
    assert _has_term("an effective method", "effective")
    assert not _has_term("effectively measured", "effective")
    assert _has_term("Mặc dù có một số phát hiện", "mặc dù")
    assert _has_term("các yếu tố trong nghiên cứu", "các yếu tố")
    assert check_question("What is the effect among students with moderate exercise?")
    assert "vague_outcome" in {
        issue.kind for issue in check_question("What is the effect because students sometimes attend?")
    }
    assert "vague_outcome" not in {
        i.kind for i in check_question("What is an effective rate among students?")
    }
    assert "vague_outcome" not in {
        issue.kind for issue in check_question("What is effectively measured among students?")
    }
    assert "vague_outcome" not in {
        issue.kind for issue in check_question("What is the effect of feedback on attitudes among teachers?")
    }
    assert check_question("", {}) == check_question("") == []
    assert check_topic("", {}) == []
    assert check_gap_statement("", {}) == []
    question = "What is the relationship between study time and exam scores among adult learners?"
    assert check_question(question, {}) == check_question(question)


def test_measure_plural_normalization_and_framework_specific_question_slots():
    for outcome in ("headache frequencies", "attitudes", "costs"):
        question = f"What is the effect of exercise on {outcome} among adults?"
        assert "vague_outcome" not in {issue.kind for issue in check_question(question)}
    assert "vague_outcome" in {
        issue.kind for issue in check_question("What is the effect of homework on students in Hanoi?")
    }

    project = Project.new("Framework slot switch")
    project.stage_work["research_questions"] = {
        "framework": "spider",
        "main_rq": "What is the effect of homework on test scores among schoolchildren?",
        "slots": {
            "population": "nurses",
            "sample": "schoolchildren",
            "outcome": "headache",
            "evaluation": "test scores",
        },
    }
    assert question_check_slots("spider", project.stage_work["research_questions"]["slots"]) == {
        "sample": "schoolchildren",
        "outcome": "test scores",
    }
    assert auto_done("main_rq_ok", project)

    project.stage_work["research_questions"]["framework"] = "pico"
    assert not auto_done("main_rq_ok", project)
    active = question_check_slots("pico", project.stage_work["research_questions"]["slots"])
    assert active == {"population": "nurses", "outcome": "headache"}


def test_all_offered_question_framework_pairs_have_two_clean_candidates():
    slots_by_framework = {
        "pico": {
            "population": "first-year university students",
            "intervention": "peer tutoring",
            "comparison": "self-study",
            "outcome": "exam scores",
            "time": "one semester",
        },
        "peo": {
            "population": "first-year university students",
            "exposure": "peer tutoring",
            "outcome": "exam scores",
        },
        "spider": {
            "sample": "first-year university students",
            "phenomenon": "peer feedback",
            "design": "interviews",
            "evaluation": "learner views",
            "research_type": "qualitative study",
        },
        "pcc": {
            "population": "first-year university students",
            "concept": "peer feedback",
            "context": "university courses",
        },
    }
    offered = {
        "descriptive": ("peo", "pico", "pcc"),
        "comparative": ("pico", "peo"),
        "relational": ("peo", "pico"),
        "causal_effect": ("pico",),
        "experience": ("spider", "peo"),
        "process": ("spider", "pcc"),
        "evaluation": ("pico", "peo"),
    }
    for kind, frameworks in offered.items():
        for framework in frameworks:
            candidates = build_candidates(kind, framework, slots_by_framework[framework])
            assert len(candidates) >= 2, (kind, framework, candidates)
            assert all(not check_question(q) for q in candidates), (kind, framework, candidates)
            assert all(len(q.split()) > 0 for q in candidates)
            for outcome in ("sleep quality scores", "clinical reasoning scores"):
                candidate_rows = build_candidates(
                    kind, framework, {**slots_by_framework[framework], "outcome": outcome}
                )
                assert candidate_rows
                assert all(f"does {outcome}" not in q.casefold() for q in candidate_rows)


def test_candidates_keep_full_slot_text_and_return_checker_failures():
    population = "adult language learners attending evening classes in regional community learning centers"
    candidates = build_candidates(
        "descriptive",
        "peo",
        {"population": population, "exposure": "weekly reading practice", "outcome": "reading frequency"},
    )
    assert candidates and all(population in candidate for candidate in candidates)
    overlong_population = "adult language learners " + "from community programs " * 8
    candidates = build_candidates(
        "descriptive",
        "peo",
        {"population": overlong_population, "exposure": "weekly reading", "outcome": "reading frequency"},
    )
    assert candidates and any(
        "too_long" in {issue.kind for issue in check_question(item)} for item in candidates
    )


def test_hypothesis_wording_is_typed_and_comparative_null_names_population():
    h1, h0 = build_hypotheses(
        "comparative", "attend tutoring", "study alone", "exam scores", "students", "higher"
    )
    assert h1.startswith("H1: Students")
    assert h0 == (
        "H0: There is no difference in exam scores between students in the attend tutoring group "
        "and those in the study alone group."
    )
    assert "students in the attend tutoring group" in h1.casefold()
    relational_h1 = build_hypotheses("relational", "study time", "", "scores", "students", "positive")[0]
    assert relational_h1.startswith("H1: There is a positive")
    project = Project.new("Question check")
    project.stage_work["research_questions"] = {
        "main_rq": "What is the relationship between study time and exam scores among students?"
    }
    assert auto_done("main_rq_ok", project)


def test_hypotheses_auto_rule_waits_for_main_rq():
    project = Project.new("Checklist")
    project.stage_work["research_questions"] = {"main_rq_type": "descriptive"}
    assert not auto_done("hypotheses_set", project)
    project.stage_work["research_questions"]["main_rq"] = "What patterns occur among students?"
    assert auto_done("hypotheses_set", project)


def test_content_examples_starters_and_gap_taxonomy_are_specific_and_bounded():
    import re
    from collections import Counter

    examples = load_rq_examples()
    assert all(len(row["why"].split()) <= 20 and len(row["why_vi"].split()) <= 20 for row in examples)
    assert all(not check_question(row["question"]) for row in examples)
    fields = Counter(row["field"] for row in examples)
    types = Counter(row["type"] for row in examples)
    assert set(fields) == {
        "education",
        "health",
        "business",
        "computing / engineering",
        "social sciences",
        "environment",
        "linguistics",
    }
    assert min(fields.values()) >= 4 and min(types.values()) >= 5
    assert len({row["why"] for row in examples}) == len(examples)
    for stage in ("literature_review", "methodology", "outline", "drafting", "revision", "submission"):
        for starter in load_workspace()[stage]["starters"]:
            assert len(re.findall(r"\b\w+\b", starter["text"])) <= 25
            assert len(re.findall(r"\b\w+\b", starter["text_vi"])) <= 25
            assert not any(
                generic in starter["text"]
                for generic in ("What is a useful next step", "How can I check whether this is complete")
            )
    gaps = {row["id"]: row for row in load_gap_types()}
    assert "conflict" in gaps["evidence"]["definition"].casefold()
    assert "not yet been studied" in gaps["knowledge"]["definition"]
    assert "practice differs" in gaps["practical"]["definition"]
