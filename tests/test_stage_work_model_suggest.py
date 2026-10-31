import json
from collections import OrderedDict

import pytest

from mentor.config import load_config
from mentor.models import STAGES_HARD_LIMITS, Project
from mentor.stages_work.model import clean_research_questions, clean_stage_work, clean_ticks
from mentor.stages_work.suggest import RQ_INSTRUCTION, SuggestError, suggest_gap_angles, suggest_questions


class FakeClient:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def complete_json(self, messages, *, schema, max_tokens):
        self.calls.append((messages, schema, max_tokens))
        return json.dumps(self.reply)


def test_stage_work_round_trip_old_projects_and_bad_data_drop_tolerantly():
    project = Project.new("Test")
    project.stage_work = {
        "topic_gap": {
            "focused_topic": "Adult reading in city schools",
            "concepts": [{"id": "c1", "main": "reading", "synonyms": ["literacy"]}],
            "ticks": {"manual": True},
        },
        "research_questions": {
            "main_rq": "What is reading frequency among adult learners?",
            "sub_rqs": ["How often do they read?"],
        },
    }
    restored = Project.from_dict(project.to_dict())
    assert Project.from_dict(restored.to_dict()).stage_work == restored.stage_work
    legacy = project.to_dict()
    legacy.pop("stage_work")
    assert Project.from_dict(legacy).stage_work == {}
    bad = {
        "unknown-stage": {"ticks": {"x": True}},
        "topic_gap": {"focused_topic": "x" * 3000, "concepts": "bad", "ticks": {"ok": True, "bad": "yes"}},
        "research_questions": "bad",
        "drafting": {"ticks": {"ok": True}},
    }
    cleaned = clean_stage_work(bad, STAGES_HARD_LIMITS)
    assert "unknown-stage" not in cleaned and "focused_topic" not in cleaned["topic_gap"]
    assert cleaned["topic_gap"]["ticks"] == {"ok": True}
    assert cleaned["drafting"]["ticks"] == {"ok": True}
    assert clean_ticks([], STAGES_HARD_LIMITS) == {}
    assert clean_research_questions({"main_rq": 123}, STAGES_HARD_LIMITS) == {}


def test_optional_gap_call_sends_only_allowed_fields_and_caches():
    cfg = load_config()
    fake = FakeClient(
        {
            "angles": [
                {
                    "angle": "A possible gap angle with too many words in this possible literature area",
                    "gap_type": "knowledge",
                    "how_to_verify": "Compare several recent studies carefully",
                }
            ]
        }
    )
    cache = OrderedDict()
    results = suggest_gap_angles(
        fake,
        topic="Adult literacy",
        field="Education",
        level="Masters",
        main_terms=["literacy"],
        language="en",
        cfg=cfg,
        cache=cache,
    )
    assert len(fake.calls) == 1 and len(results) == 1
    messages, _, cap = fake.calls[0]
    prompt = " ".join(message["content"] for message in messages)
    assert len(prompt) < 3000 and cap == cfg.stages.gap_angles_max_tokens
    assert "Adult literacy" in prompt and "Education" in prompt and "literacy" in prompt
    assert all(term not in prompt for term in ("project", "target journal", "chat text", "memory text"))
    assert len(results[0]["angle"].split()) <= 20 and len(results[0]["how_to_verify"].split()) <= 12
    suggest_gap_angles(
        fake,
        topic="Adult literacy",
        field="Education",
        level="Masters",
        main_terms=["literacy"],
        language="en",
        cfg=cfg,
        cache=cache,
    )
    assert len(fake.calls) == 1


def test_optional_question_call_has_small_exact_prompt_and_configured_budget():
    cfg = load_config()
    fake = FakeClient(
        {
            "questions": [
                {
                    "question": "What is reading frequency among adult learners?",
                    "type": "descriptive",
                    "framework": "peo",
                }
            ]
        }
    )
    result = suggest_questions(
        fake,
        topic="Adult literacy",
        gap="Few studies measure reading frequency",
        level="Masters",
        language="vi",
        cfg=cfg,
    )
    assert result[0]["framework"] == "peo"
    messages, _, cap = fake.calls[0]
    prompt = " ".join(message["content"] for message in messages)
    assert len(prompt) < 2500 and cap == cfg.stages.rq_suggest_max_tokens
    assert all(term not in prompt for term in ("project", "target journal", "chat text", "memory text"))


def test_malformed_stage_fields_are_dropped_without_coercion_or_membership_errors():
    malformed = {
        "topic_gap": {
            "concepts": [
                {"id": [], "main": 42, "synonyms": "wrong"},
                {
                    "id": "same",
                    "main": "one",
                    "synonyms": [
                        {"id": "syn", "text": "one synonym"},
                        {"id": "syn", "text": "two synonym"},
                        "legacy synonym",
                    ],
                },
                {"id": "same", "main": "two"},
            ],
            "gap_notes": [{"id": "", "missing": []}, {"id": "", "missing": "note"}],
            "ideas": [
                {"id": {}, "angle": "idea", "gap_type": []},
                {"id": "", "angle": "good", "gap_type": "knowledge"},
            ],
            "significance": {
                "benefit": "yes",
                "benefit_note": [],
                "change": True,
                "change_note": "ok",
                "arbitrary": True,
            },
        },
        "research_questions": {
            "main_rq": [],
            "main_rq_type": [],
            "question_type": {},
            "framework": [],
            "slots": {"population": 3, "outcome": "scores", "extra": "bad"},
            "sub_rqs": [
                {"id": "dup", "text": "first"},
                {"id": "dup", "text": "second"},
                {"id": [], "text": "third"},
                9,
            ],
            "finer": {"feasible": "true", "bad": True, "ethical": False},
            "hypotheses": {"h1": [], "h0": "valid", "bad": "no"},
            "hypothesis_inputs": {
                "direction": [],
                "group": [],
                "comparison": "group B",
                "outcome": 5,
                "population": "students",
                "extra": "no",
            },
        },
    }
    clean = clean_stage_work(malformed, STAGES_HARD_LIMITS)
    rq = clean["research_questions"]
    assert (
        "main_rq" not in rq
        and "main_rq_type" not in rq
        and "question_type" not in rq
        and "framework" not in rq
    )
    assert rq["slots"] == {"outcome": "scores"}
    assert len({x["id"] for x in rq["sub_rqs"]}) == 3
    assert rq["finer"] == {"ethical": False}
    assert rq["hypotheses"] == {"h0": "valid"}
    assert rq["hypothesis_inputs"] == {"comparison": "group B", "population": "students"}
    topic = clean["topic_gap"]
    assert len({x["id"] for x in topic["concepts"]}) == 3
    synonyms = topic["concepts"][1]["synonyms"]
    assert len({x["id"] for x in synonyms}) == 3
    assert [x["text"] for x in synonyms] == ["one synonym", "two synonym", "legacy synonym"]
    assert len({x["id"] for x in topic["gap_notes"]}) == 2
    assert len(topic["ideas"]) == 1 and topic["ideas"][0]["id"]
    assert topic["significance"] == {"change": True, "change_note": "ok"}


def test_suggestion_prompt_enum_schema_character_caps_and_invalid_reply_not_cached():
    cfg = load_config()
    fake = FakeClient(
        {
            "questions": [
                {"question": "x" * (cfg.stages.question_chars + 1), "type": "descriptive", "framework": "peo"}
            ]
        }
    )
    cache = OrderedDict()
    with pytest.raises(SuggestError):
        suggest_questions(fake, topic="topic", gap="gap", level="", language="en", cfg=cfg, cache=cache)
    assert not cache
    messages, schema, _ = fake.calls[0]
    assert messages[0]["content"] == RQ_INSTRUCTION
    assert "<<<" in messages[1]["content"] and ">>>" in messages[1]["content"]
    assert schema["properties"]["questions"]["items"]["properties"]["type"]["enum"]
    assert schema["properties"]["questions"]["items"]["properties"]["framework"]["enum"]
