import json
from dataclasses import replace

import pytest

from mentor.config import load_config
from mentor.models import Message, Project
from mentor.writing.assistant import (
    CHECK_SCHEMA,
    SYSTEM_INSTRUCTION,
    CheckError,
    Suggestion,
    apply_suggestion,
    check_paragraph,
    parse_check_reply,
    rebase_suggestions_after_apply,
)


class FakeClient:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def complete_json(self, messages, *, schema, max_tokens):
        self.calls.append((messages, schema, max_tokens))
        return self.reply


def test_check_prompt_isolated_and_cached():
    cfg = load_config()
    project_secret = "PRIVATE PROJECT TOPIC"
    project = Project.new(project_secret)
    project.details.field = "PRIVATE FIELD DETAILS"
    project.details.topic = "PRIVATE PROJECT TOPIC DETAILS"
    project.messages.append(Message("user", "PRIVATE CHAT HISTORY", project.current_stage_id))
    memory = "PRIVATE MEMORY SUMMARY"
    project.memory_summary = memory
    text = "This are wrong."
    reply = json.dumps({"items": [{
        "kind": "grammar", "original": "are", "fix": "\"is\"", "reason": "Agreement",
    }]})
    fake = FakeClient(reply)
    cache = {}
    result = check_paragraph(fake, text, ["grammar"], cfg, cache=cache, cache_scope="deepseek:model")
    messages, schema, tokens = fake.calls[0]
    assert len(messages) == 2 and messages[0]["content"] == SYSTEM_INSTRUCTION
    assert messages[1]["content"].endswith(text + "\n>>>")
    assert all(secret not in str(messages) for secret in (
        project_secret, project.details.field, project.details.topic, project.messages[0].content,
        project.memory_summary,
    ))
    assert sum(len(message["content"]) for message in messages) <= len(text) + 2000
    assert schema == CHECK_SCHEMA and tokens == cfg.assistant.check_max_tokens
    assert result.suggestions[0].start == text.index("are")
    assert check_paragraph(fake, text, ["grammar"], cfg, cache=cache, cache_scope="deepseek:model") == result
    assert len(fake.calls) == 1


def test_check_and_apply_spans_include_leading_and_trailing_whitespace():
    cfg = load_config()
    text = "  This are useful. "
    fake = FakeClient(json.dumps({"items": [{
        "kind": "grammar", "original": "are", "fix": "\"is\"", "reason": "Agreement",
    }]}))
    result = check_paragraph(fake, text, ["grammar"], cfg)
    suggestion = result.suggestions[0]
    assert (suggestion.start, suggestion.end) == (text.index("are"), text.index("are") + 3)
    assert apply_suggestion(text, suggestion) == "  This is useful. "


def test_cache_distinguishes_raw_whitespace_for_valid_apply_spans():
    cfg = load_config()
    reply = json.dumps({"items": [{
        "kind": "grammar", "original": "are", "fix": "\"is\"", "reason": "Agreement",
    }]})
    fake = FakeClient(reply)
    cache = {}
    check_paragraph(fake, "This are useful.", ["grammar"], cfg, cache=cache)
    second_text = "  This are useful. "
    second = check_paragraph(fake, second_text, ["grammar"], cfg, cache=cache)
    assert len(fake.calls) == 2
    assert apply_suggestion(second_text, second.suggestions[0]) == "  This is useful. "


def test_cache_key_covers_text_kinds_scope_and_lru_and_parse_failures_are_not_cached():
    cfg = load_config()
    cfg = replace(cfg, assistant=replace(cfg.assistant, cache_entries=2))
    fake = FakeClient('{"items":[]}')
    cache = {}
    check_paragraph(fake, "One.", ["grammar"], cfg, cache=cache, cache_scope="a")
    check_paragraph(fake, "Two.", ["grammar"], cfg, cache=cache, cache_scope="a")
    check_paragraph(fake, "One.", ["grammar"], cfg, cache=cache, cache_scope="a")
    assert len(cache) == 2 and len(fake.calls) == 2
    check_paragraph(fake, "Three.", ["grammar"], cfg, cache=cache, cache_scope="a")
    assert len(cache) == 2
    # One was recently used, so it stays in the LRU cache and still avoids a call.
    check_paragraph(fake, "One.", ["grammar"], cfg, cache=cache, cache_scope="a")
    assert len(fake.calls) == 3
    # Two was evicted by Three, so the original request now needs a fresh call.
    check_paragraph(fake, "Two.", ["grammar"], cfg, cache=cache, cache_scope="a")
    assert len(fake.calls) == 4
    check_paragraph(fake, "Two.", ["tone"], cfg, cache=cache, cache_scope="a")
    check_paragraph(fake, "Two.", ["grammar"], cfg, cache=cache, cache_scope="b")
    assert len(fake.calls) == 6

    broken = FakeClient("not json")
    for _ in range(2):
        with pytest.raises(CheckError):
            check_paragraph(broken, "bad.", ["grammar"], cfg, cache=cache)
    assert len(broken.calls) == 2


def test_validation_and_parse_safety():
    cfg = load_config()
    fake = FakeClient('{"items":[]}')
    cases = [
        (" ", ["grammar"], "assistant.error.empty"),
        ("x" * (cfg.assistant.max_paragraph_chars + 1), ["grammar"], "assistant.error.too_long"),
        ("abc", [], "assistant.error.no_kinds"),
    ]
    for text, kinds, key in cases:
        with pytest.raises(CheckError) as caught:
            check_paragraph(fake, text, kinds, cfg)
        assert caught.value.message_key == key
    assert not fake.calls
    with pytest.raises(CheckError):
        parse_check_reply("not json", "abc", ["grammar"], 2)
    with pytest.raises(CheckError):
        parse_check_reply('{"items":{}}', "abc", ["grammar"], 2)


def test_parse_drops_unrequested_mismatch_and_protected_changes():
    text = "The results from 2020 support (Smith et al., 2020a) [2, 5–7]."
    items = [
        {
            "kind": "tone", "original": "The   results", "fix": "\"The findings\"",
            "reason": "  Clear\n wording\x00",
        },
        {"kind": "grammar", "original": "support", "fix": "\"supports\"", "reason": "grammar"},
        {"kind": "grammar", "original": "missing", "fix": "\"gone\"", "reason": "missing"},
        {"kind": "grammar", "original": "2020", "fix": "\"2021\"", "reason": "number"},
        {"kind": "grammar", "original": "(Smith et al., 2020a)", "fix": "\"(Jones et al., 2020a)\"",
         "reason": "citation"},
        {"kind": "grammar", "original": "support", "fix": "\"support\"", "reason": "same"},
        {"kind": "clarity", "original": "results", "fix": "\"findings\"", "reason": "unrequested"},
    ]
    parsed = parse_check_reply("```json\n" + json.dumps({"items": items}) + "\n```", text,
                               ["tone", "grammar"], 10)
    assert len(parsed.suggestions) == 2
    assert parsed.suggestions[0].start == 0
    assert parsed.suggestions[0].reason == "Clear wording"
    assert parsed.dropped == 5


def test_tone_guard_drops_new_claim_but_keeps_neutral_and_grammar_fixes():
    text = (
        "This study investigate the effect of sleep on exam score. "
        "Students which sleeps less than six hours performs worse (Smith et al., 2021). "
        "The results is very good and shows a big effect."
    )
    items = [
        {
            "kind": "tone", "original": "The results is very good and shows a big effect.",
            "fix": "\"The results are statistically significant and indicate a substantial effect.\"",
            "reason": "Report the test and effect size",
        },
        {"kind": "tone", "original": "very good", "fix": "\"favourable\"", "reason": "More formal"},
        {
            "kind": "grammar", "original": "study investigate", "fix": "\"study investigates\"",
            "reason": "Agreement",
        },
        {
            "kind": "grammar", "original": "Students which sleeps", "fix": "\"Students who sleep\"",
            "reason": "Agreement",
        },
    ]
    parsed = parse_check_reply(json.dumps({"items": items}), text, ["tone", "grammar"], 10)

    assert [(item.kind, item.original, item.fix) for item in parsed.suggestions] == [
        ("grammar", "study investigate", "study investigates"),
        ("grammar", "Students which sleeps", "Students who sleep"),
        ("tone", "very good", "favourable"),
    ]
    assert parsed.dropped == 1


def test_quoted_fix_applies_only_paper_text_from_real_reply_shape():
    text = "The results are promising."
    reply = json.dumps({"items": [{
        "kind": "clarity", "original": text,
        "fix": '"The results are promising and indicate a substantial effect"; report the effect size.',
        "reason": "More precise wording",
    }]})
    parsed = parse_check_reply(reply, text, ["clarity"], 2)
    assert parsed.suggestions[0].fix == "The results are promising and indicate a substantial effect"
    assert apply_suggestion(text, parsed.suggestions[0]) == (
        "The results are promising and indicate a substantial effect"
    )


def test_unquoted_fix_is_dropped():
    text = "She wrote sleep matters twice."
    item = {"kind": "grammar", "original": "sleep matters", "fix": "sleep is important", "reason": "Grammar"}
    parsed = parse_check_reply(json.dumps({"items": [item]}), text, ["grammar"], 2)
    assert parsed.suggestions == ()
    assert parsed.dropped == 1


def test_quoted_fix_preserves_quotes_inside_replacement():
    text = "She wrote sleep matters twice."
    item = {
        "kind": "clarity", "original": text,
        "fix": '"She wrote "sleep matters" twice."', "reason": "Clearer wording",
    }
    parsed = parse_check_reply(json.dumps({"items": [item]}), text, ["clarity"], 2)
    assert parsed.suggestions[0].fix == 'She wrote "sleep matters" twice.'


def test_claim_guard_drops_quoted_claim_escalation():
    text = "The results are promising."
    item = {
        "kind": "tone", "original": text, "fix": '"The results are statistically significant."',
        "reason": "More precise wording",
    }
    parsed = parse_check_reply(json.dumps({"items": [item]}), text, ["tone"], 2)
    assert parsed.suggestions == ()
    assert parsed.dropped == 1


def test_tone_guard_allows_existing_terms_and_only_checks_tone_or_clarity():
    text = "It is significantly better. The outcome is because of sleep."
    items = [
        {"kind": "tone", "original": "significantly better", "fix": "\"significantly higher\"",
         "reason": "More precise"},
        {"kind": "tone", "original": "because of", "fix": "\"due to\"", "reason": "More formal"},
        {"kind": "grammar", "original": "better", "fix": "\"proven better\"",
         "reason": "Grammar example"},
    ]
    parsed = parse_check_reply(json.dumps({"items": items}), text, ["tone", "grammar"], 10)
    assert len(parsed.suggestions) == 3
    assert parsed.dropped == 0


def test_tone_guard_uses_case_insensitive_whole_word_terms():
    text = "Causes are unclear. The explanation is because of sleep."
    items = [
        {"kind": "clarity", "original": "Causes are unclear.",
         "fix": "\"Causes are unclear and causes are likely.\"", "reason": "Avoid overclaiming"},
        {"kind": "tone", "original": "because of", "fix": "\"due to\"", "reason": "More formal"},
    ]
    parsed = parse_check_reply(json.dumps({"items": items}), text, ["tone", "clarity"], 10)
    assert [(item.original, item.fix) for item in parsed.suggestions] == [("because of", "due to")]
    assert parsed.dropped == 1


def test_tone_guard_accepts_same_term_with_case_change_and_because_of():
    text = "Causes of poor sleep vary. The result is due to stress."
    items = [
        {"kind": "tone", "original": "Causes of poor sleep vary.",
         "fix": "\"causes of poor sleep vary.\"", "reason": "Style"},
        {"kind": "tone", "original": "due to", "fix": "\"because of\"", "reason": "More formal"},
    ]
    parsed = parse_check_reply(json.dumps({"items": items}), text, ["tone"], 10)
    assert len(parsed.suggestions) == 2
    assert parsed.dropped == 0


def test_clearly_guard_allows_descriptive_adverb_but_blocks_certainty_construction():
    text = "We described the procedure in a clear way. The results are promising."
    items = [
        {"kind": "clarity", "original": "in a clear way", "fix": "\"clearly\"", "reason": "Concise"},
        {"kind": "clarity", "original": "The results are promising.",
         "fix": "\"The results clearly indicate a strong effect.\"", "reason": "More precise"},
    ]
    parsed = parse_check_reply(json.dumps({"items": items}), text, ["clarity"], 10)
    assert [(item.original, item.fix) for item in parsed.suggestions] == [("in a clear way", "clearly")]
    assert parsed.dropped == 1


@pytest.mark.parametrize("term", [
    "p-value", "p‐value", "p‑value", "p‒value", "p–value", "p−value", "p value",
    "p < .05", "p ≤ .05", "p ＜ .05", "undoubtedly effective", "unquestionably effective",
    "it is clear that this works", "clearly indicates", "certainly effective",
])
def test_tone_guard_drops_added_statistical_and_certainty_terms(term):
    text = "The result is promising."
    item = {"kind": "tone", "original": "promising", "fix": f"\"{term} promising\"", "reason": "More precise"}
    parsed = parse_check_reply(json.dumps({"items": [item]}), text, ["tone"], 2)
    assert parsed.suggestions == ()
    assert parsed.dropped == 1


def test_system_instruction_warns_against_claim_escalation():
    assert (
        "must not add claims, evidence, statistics, causality, certainty, or quantities"
        in SYSTEM_INSTRUCTION
    )


@pytest.mark.parametrize(("text", "original", "fix"), [
    ("This cites (Smith, 2020) in the paragraph.", "Smith", "Jones"),
    ("The range is 10 units.", "10", "10 to 20"),
])
def test_parse_drops_protected_token_changes_outside_or_inside_span(text, original, fix):
    reply = json.dumps({"items": [{
        "kind": "clarity", "original": original, "fix": f"\"{fix}\"", "reason": "Preserve facts",
    }]})
    parsed = parse_check_reply(reply, text, ["clarity"], 2)
    assert parsed.suggestions == ()
    assert parsed.dropped == 1


def test_parse_unknown_kind_invalid_fields_dedupes_caps_in_priority_order_and_cleans_reason():
    text = "First wrong. Second wrong. Third wrong."
    items = [
        {"kind": "unknown", "original": "First", "fix": "\"Opening\"", "reason": "unknown"},
        {"kind": "grammar", "original": "Second", "fix": "\"Middle\"", "reason": ""},
        {"kind": "grammar", "original": "Third", "fix": "\"Final\"", "reason": "third"},
        {"kind": "grammar", "original": "First", "fix": "\"Opening\"", "reason": "first\n\x00 reason"},
        {"kind": "grammar", "original": "First", "fix": "\"Opening\"", "reason": "duplicate"},
    ]
    parsed = parse_check_reply(json.dumps({"items": items}), text, ["grammar"], 1)
    assert [item.original for item in parsed.suggestions] == ["Third"]
    assert parsed.dropped == 4

    prioritized = [
        {"kind": "grammar", "original": "Third", "fix": "\"Final\"", "reason": "r" * 140},
        {"kind": "grammar", "original": "First", "fix": "\"Opening\"", "reason": "first"},
    ]
    parsed = parse_check_reply(json.dumps({"items": prioritized}), text, ["grammar"], 2)
    assert [item.original for item in parsed.suggestions] == ["First", "Third"]
    assert len(parsed.suggestions[1].reason) == 120 and parsed.suggestions[1].reason.endswith("…")


def test_apply_suggestion_uses_span_then_fallback():
    suggestion = Suggestion("grammar", "bad", "good", "reason", 0, 3)
    assert apply_suggestion("bad phrase", suggestion) == "good phrase"
    assert apply_suggestion("x bad", suggestion) is None
    assert apply_suggestion("missing", suggestion) is None


def test_apply_duplicate_sentence_suggestion_never_falls_back_to_second_occurrence():
    text = "The results is very good and shows a big effect. The results is very good and shows a big effect."
    first = Suggestion("grammar", "The results is", "The results are", "Agreement", 0, 14)
    changed = apply_suggestion(text, first)
    assert changed == (
        "The results are very good and shows a big effect. "
        "The results is very good and shows a big effect."
    )
    whole_first = Suggestion(
        "tone", "The results is very good and shows a big effect.", "The results are promising.",
        "More formal", 0, 49,
    )
    assert apply_suggestion(changed, whole_first) is None


def test_rebase_later_suggestion_and_invalidate_overlapping_suggestion():
    suggestions = [
        Suggestion("grammar", "bad", "better", "Fix", 0, 3),
        Suggestion("tone", "bad phrase", "formal phrase", "Tone", 0, 10),
        Suggestion("grammar", "later", "after", "Fix", 15, 20),
    ]
    rebased, invalidated = rebase_suggestions_after_apply(suggestions, 0)
    assert invalidated == {1}
    assert (rebased[2].start, rebased[2].end) == (18, 23)


def test_sequential_apply_does_not_invalidate_completed_suggestion():
    text = "A large number of participants sleeps."
    suggestions = [
        Suggestion("tone", "A large number of", "Many", "Concise", 0, 17),
        Suggestion("grammar", "participants sleeps", "participants sleep", "Agreement", 18, 37),
    ]
    changed = apply_suggestion(text, suggestions[0])
    assert changed == "Many participants sleeps."
    rebased, invalidated = rebase_suggestions_after_apply(suggestions, 0)
    assert invalidated == set()
    assert (rebased[1].start, rebased[1].end) == (5, 24)

    changed = apply_suggestion(changed, rebased[1])
    assert changed == "Many participants sleep."
    _, invalidated = rebase_suggestions_after_apply(rebased, 1, applied_indices={0})
    assert invalidated == set()
