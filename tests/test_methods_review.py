import json
from collections import OrderedDict
from dataclasses import replace

import pytest

from mentor.config import load_config
from mentor.methods.review import (
    REVIEW_INSTRUCTION,
    REVIEW_SCHEMA,
    ReviewError,
    parse_review_reply,
    review_items,
)


class FakeClient:
    def __init__(self):
        self.calls = []

    def complete_json(self, messages, *, schema, max_tokens):
        self.calls.append((messages, schema, max_tokens))
        return (
            '{"items":[{"n":1,"kind":"leading","fix":"\\"How satisfied are you?\\"",'
            '"reason":"Leading phrase suggests an answer"}]}'
        )


def test_review_is_user_triggered_cached_and_context_free():
    cfg = load_config()
    cfg = replace(cfg, methods=replace(cfg.methods, review_max_tokens=321))
    client = FakeClient()
    cache = OrderedDict()
    first = review_items(client, ["Don't you agree?"], "vi", cfg, cache)
    second = review_items(client, ["Don't you agree?"], "vi", cfg, cache)
    assert first == second
    assert len(client.calls) == 1
    messages, schema, tokens = client.calls[0]
    assert tokens == 321
    assert messages[0]["content"] == REVIEW_INSTRUCTION
    assert "Reason language: Vietnamese" in messages[1]["content"]
    assert "project" not in messages[1]["content"].lower()
    assert schema is REVIEW_SCHEMA
    assert "minimum" not in str(schema) and "maximum" not in str(schema)


def test_parser_keeps_valid_first_rows_drops_bad_rows_and_ignores_extra_fields():
    payload = {
        "items": [
            {
                "n": 1,
                "kind": "leading",
                "fix": '"Clear wording"',
                "reason": "Good short reason",
                "extra": True,
            },
            {"n": 1, "kind": "negative", "fix": '"Second fix"', "reason": "Duplicate"},
            {"n": 2, "kind": "not-a-kind", "fix": '"bad"', "reason": "bad"},
            {"n": True, "kind": "leading", "fix": '"bad"', "reason": "bad"},
        ],
        "ignored": "permitted top-level metadata",
    }
    result = parse_review_reply(json.dumps(payload), 2)
    assert len(result) == 1 and result[0]["fix"] == "Clear wording"
    assert len(result[0]["reason"].split()) <= 12
    assert parse_review_reply('{"items":[]}', 3) == []
    with pytest.raises(ReviewError):
        parse_review_reply('{"wrong":[]}', 3)


def test_review_prompt_is_fixed_compact_and_contains_only_item_text(monkeypatch):
    cfg = load_config()
    client = FakeClient()
    cache = OrderedDict()
    secret = "SECRET_API_KEY_6C"
    monkeypatch.setenv(cfg.llm.api_key_env, secret)
    item_text = "A wording question"
    review_items(client, [item_text, "A second question"], "en", cfg, cache)
    review_items(client, ["Different question"], "vi", cfg, cache)
    first, second = client.calls
    assert first[0][0]["content"] == second[0][0]["content"] == REVIEW_INSTRUCTION
    prompt = "\n".join(message["content"] for message in first[0])
    assert item_text in prompt
    assert "Reason language: English" in first[0][1]["content"]
    assert secret not in prompt
    assert len(first[0][1]["content"]) < cfg.methods.review_max_items * cfg.methods.review_item_chars + 100


def test_review_maximum_prompt_size_is_bounded_by_configured_items_and_chars():
    cfg = load_config()
    items = ["x" * cfg.methods.review_item_chars] * cfg.methods.review_max_items
    client = FakeClient()
    review_items(client, items, "en", cfg, OrderedDict())
    user_message = client.calls[0][0][1]["content"]
    assert len(user_message) <= cfg.methods.review_max_items * cfg.methods.review_item_chars + 500
