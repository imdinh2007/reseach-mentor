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
        "kind": "grammar", "original": "are", "fix": "is", "reason": "Agreement",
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
            "kind": "tone", "original": "The   results", "fix": "The findings",
            "reason": "  Clear\n wording\x00",
        },
        {"kind": "grammar", "original": "support", "fix": "supports", "reason": "grammar"},
        {"kind": "grammar", "original": "missing", "fix": "gone", "reason": "missing"},
        {"kind": "grammar", "original": "2020", "fix": "2021", "reason": "number"},
        {"kind": "grammar", "original": "(Smith et al., 2020a)", "fix": "(Jones et al., 2020a)",
         "reason": "citation"},
        {"kind": "grammar", "original": "support", "fix": "support", "reason": "same"},
        {"kind": "clarity", "original": "results", "fix": "findings", "reason": "unrequested"},
    ]
    parsed = parse_check_reply("```json\n" + json.dumps({"items": items}) + "\n```", text,
                               ["tone", "grammar"], 10)
    assert len(parsed.suggestions) == 2
    assert parsed.suggestions[0].start == 0
    assert parsed.suggestions[0].reason == "Clear wording"
    assert parsed.dropped == 5


@pytest.mark.parametrize(("text", "original", "fix"), [
    ("This cites (Smith, 2020) in the paragraph.", "Smith", "Jones"),
    ("The range is 10 units.", "10", "10 to 20"),
])
def test_parse_drops_protected_token_changes_outside_or_inside_span(text, original, fix):
    reply = json.dumps({"items": [{
        "kind": "clarity", "original": original, "fix": fix, "reason": "Preserve facts",
    }]})
    parsed = parse_check_reply(reply, text, ["clarity"], 2)
    assert parsed.suggestions == ()
    assert parsed.dropped == 1


def test_parse_unknown_kind_invalid_fields_dedupes_caps_in_priority_order_and_cleans_reason():
    text = "First wrong. Second wrong. Third wrong."
    items = [
        {"kind": "unknown", "original": "First", "fix": "Opening", "reason": "unknown"},
        {"kind": "grammar", "original": "Second", "fix": "Middle", "reason": ""},
        {"kind": "grammar", "original": "Third", "fix": "Final", "reason": "third"},
        {"kind": "grammar", "original": "First", "fix": "Opening", "reason": "first\n\x00 reason"},
        {"kind": "grammar", "original": "First", "fix": "Opening", "reason": "duplicate"},
    ]
    parsed = parse_check_reply(json.dumps({"items": items}), text, ["grammar"], 1)
    assert [item.original for item in parsed.suggestions] == ["Third"]
    assert parsed.dropped == 4

    prioritized = [
        {"kind": "grammar", "original": "Third", "fix": "Final", "reason": "r" * 140},
        {"kind": "grammar", "original": "First", "fix": "Opening", "reason": "first"},
    ]
    parsed = parse_check_reply(json.dumps({"items": prioritized}), text, ["grammar"], 2)
    assert [item.original for item in parsed.suggestions] == ["First", "Third"]
    assert len(parsed.suggestions[1].reason) == 120 and parsed.suggestions[1].reason.endswith("…")


def test_apply_suggestion_uses_span_then_fallback():
    suggestion = Suggestion("grammar", "bad", "good", "reason", 0, 3)
    assert apply_suggestion("bad phrase", suggestion) == "good phrase"
    assert apply_suggestion("x bad", suggestion) == "x good"
    assert apply_suggestion("missing", suggestion) is None
