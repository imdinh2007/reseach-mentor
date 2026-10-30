import json
from collections import OrderedDict

import pytest

from mentor.config import load_config
from mentor.gym.drill import GRADE_SCHEMA, TOPIC_SCHEMA, GradeError, grade_paraphrase, parse_grade_reply


class FakeClient:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def complete_json(self, messages, *, schema, max_tokens):
        self.calls.append((messages, schema, max_tokens))
        return self.reply


def test_anthropic_schemas_avoid_unsupported_constraints():
    forbidden = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
                 "minLength", "maxLength", "maxItems", "pattern"}

    def visit(value):
        if isinstance(value, dict):
            assert not forbidden.intersection(value)
            assert not (isinstance(value.get("minItems"), int) and value["minItems"] > 1)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(GRADE_SCHEMA)
    visit(TOPIC_SCHEMA)


def test_parser_locates_issue_and_preserves_meaning_gate():
    payload = {"score": 95.0, "band": "excellent", "meaning_kept": False,
               "issues": [{"original": "a lot of", "fix": "substantial", "kind": "register",
                           "reason": "Use a more precise academic phrase here please for "
                                    "this particular research context."}]}
    result = parse_grade_reply(json.dumps(payload), "We collected a lot of data.", 5)
    assert result.band == "meaning_changed"
    assert result.passed is False
    assert result.issues[0].reason == (
        "Use a more precise academic phrase here please for this particular research"
    )


def test_near_copy_and_cached_repeat_do_not_call_twice():
    cfg = load_config()
    client = FakeClient('{"score":90,"band":"good","meaning_kept":true,"issues":[]}')
    cache = OrderedDict()
    with pytest.raises(GradeError, match="near_copy"):
        grade_paraphrase(client, "We got some data.", "we got some data!", "English", cfg, cache)
    assert not client.calls
    paraphrase = "The team collected several observations."
    grade_paraphrase(client, "We got some data.", paraphrase, "English", cfg, cache)
    grade_paraphrase(client, "We got some data.", paraphrase, "English", cfg, cache)
    assert len(client.calls) == 1
    assert client.calls[0][2] == cfg.gym.grade_max_tokens
    assert "project" not in client.calls[0][0][1]["content"].lower()
    assert "history" not in client.calls[0][0][1]["content"].lower()
    assert "sk-test-secret" not in repr(client.calls[0][0])
    assert sum(len(message["content"]) for message in client.calls[0][0]) < 2000


def test_invalid_reply_types_and_invalid_spans_are_safe():
    for score in (True, 101, "80"):
        payload = {"score": score, "band": "good", "meaning_kept": True, "issues": []}
        with pytest.raises(GradeError):
            parse_grade_reply(json.dumps(payload), "A paraphrase.", 5)
    payload = {"score": 70, "band": "needs_work", "meaning_kept": True, "issues": [
        {"original": "missing", "fix": "clearer wording", "kind": "register", "reason": "Be precise."},
        {"original": "unclear", "fix": "specific wording", "kind": "word_choice", "reason": "Choose a noun."},
    ]}
    parsed = parse_grade_reply(json.dumps(payload), "The sample changed.", 1)
    assert parsed.issues == ()


def test_identical_fixes_and_whole_sentence_excellent_issues_are_dropped():
    payload = {"score": 98, "band": "excellent", "meaning_kept": True, "issues": [
        {"original": "This finding is not consistent with the earlier trial.",
         "fix": " this finding is not consistent with the earlier trial. ",
         "kind": "register", "reason": "No change needed."},
        {"original": "The result is unclear", "fix": "The result is uncertain",
         "kind": "word_choice", "reason": "Prefer a precise term."},
    ]}
    result = parse_grade_reply(json.dumps(payload), "The result is unclear in this sample", 5)
    assert [issue.original for issue in result.issues] == ["The result is unclear"]


@pytest.mark.parametrize("raw", [
    "not json", "[]", '{"band":"good","meaning_kept":true,"issues":[]}',
    '{"score":80.5,"band":"good","meaning_kept":true,"issues":[]}',
    '{"score":80,"band":"unknown","meaning_kept":true,"issues":[]}',
])
def test_grade_parser_rejects_malformed_and_invalid_fields(raw):
    with pytest.raises(GradeError):
        parse_grade_reply(raw, "A revised paraphrase.", 5)


def test_grade_parser_ignores_extra_top_level_field_and_filters_enum_overlap_and_excess():
    payload = {"score": 80, "band": "good", "meaning_kept": True, "issues": [
        {"original": "revised", "fix": "updated", "kind": "register", "reason": "Use this."},
        {"original": "revised paraphrase", "fix": "a clearer sentence", "kind": "grammar",
         "reason": "Overlaps the previous span."},
        {"original": "paraphrase", "fix": "rewording", "kind": "unknown", "reason": "Bad kind."},
        {"original": "A", "fix": "An", "kind": "word_choice", "reason": "Choose an article."},
        {"original": "revised", "fix": "changed", "kind": "meaning", "reason": "One too many."},
    ], "ignored": "provider metadata"}
    grade = parse_grade_reply(json.dumps(payload), "A revised paraphrase.", 2)
    assert [issue.original for issue in grade.issues] == ["A", "revised"]


def test_instruction_stays_fixed_and_prompt_is_bounded_at_max_paraphrase_length():
    cfg = load_config()
    replies = ['{"score":90,"band":"good","meaning_kept":true,"issues":[]}'] * 2
    client = FakeClient(replies[0])
    maximum = cfg.gym.max_paraphrase_chars
    grade_paraphrase(client, "Original sentence.", "A" * maximum, "English", cfg)
    grade_paraphrase(client, "Another original.", "B" * maximum, "English", cfg)
    assert client.calls[0][0][0] == client.calls[1][0][0]
    assert max(sum(len(message["content"]) for message in call[0]) for call in client.calls) < 1300
    assert all(call[2] == cfg.gym.grade_max_tokens for call in client.calls)


def test_grade_prompt_reason_language_is_explicitly_vietnamese():
    cfg = load_config()
    client = FakeClient('{"score":90,"band":"good","meaning_kept":true,"issues":[]}')
    grade_paraphrase(client, "Informal source sentence.", "A suitable academic paraphrase.",
                     "Vietnamese", cfg)
    assert client.calls[0][0][1]["content"].endswith("Reason language: Vietnamese")


def test_topic_generation_sends_only_capped_field_and_topic_and_caches():
    from mentor.gym.drill import generate_topic_sentences

    rows = [{"text": f"We got data about local service access number {index}.",
             "skill": "vague_words", "difficulty": 2,
             "example": f"The team collected data about local service access number {index}."}
            for index in range(10)]
    client = FakeClient(json.dumps({"items": rows}))
    cfg = load_config()
    cache = OrderedDict()
    first = generate_topic_sentences(client, "Education" * 40, "School access", cfg, cache)
    again = generate_topic_sentences(client, "Education" * 40, "School access", cfg, cache)
    assert first == again and len(first) == 10
    assert len(client.calls) == 1
    messages, _, maximum = client.calls[0]
    assert maximum == cfg.gym.topic_max_tokens
    assert "Education" * 20 in messages[1]["content"]
    assert "School access" in messages[1]["content"]
    assert "history" not in messages[1]["content"].lower()
    assert "project" not in messages[1]["content"].lower()
    assert "exactly 10" in messages[0]["content"]
    assert "Count:" not in messages[1]["content"]
