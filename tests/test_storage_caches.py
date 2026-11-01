from mentor.config import load_config
from mentor.gym.bank import DrillSentence
from mentor.gym.drill import Grade, Issue
from mentor.storage.caches import decode_caches, encode_caches
from mentor.writing.assistant import CheckResult, Suggestion


def test_paid_cache_codecs_rebuild_dataclasses_and_drop_bad_values():
    caps = {
        name: 2
        for name in (
            "assistant_cache",
            "live_cache",
            "gym_grade_cache",
            "gym_topic_cache",
            "stage_suggest_cache",
            "methods_review_cache",
        )
    }
    values = {
        "assistant_cache": {"a": CheckResult((Suggestion("grammar", "a", "b", "r", 0, 1),), 1)},
        "live_cache": {"l": {"status": "ok", "items": []}},
        "gym_grade_cache": {
            "g": Grade(90, "excellent", True, (Issue("a", "b", "grammar", "reason", 0, 1),), True)
        },
        "gym_topic_cache": {"t": [DrillSentence(str(i), "text", "hedging", 1, "example") for i in range(10)]},
        "stage_suggest_cache": {"s": [{"question": "q", "type": "descriptive", "framework": "pico"}]},
        "methods_review_cache": {"m": [{"n": 1, "kind": "leading", "fix": "q", "reason": "clear"}]},
    }
    decoded = decode_caches(encode_caches(values, caps), caps)
    assert decoded == values
    assert isinstance(decoded["assistant_cache"]["a"], CheckResult)
    assert isinstance(decoded["gym_grade_cache"]["g"], Grade)
    assert isinstance(decoded["gym_topic_cache"]["t"][0], DrillSentence)
    malformed = {name: {"bad": "wrong shape"} for name in caps}
    assert decode_caches(malformed, caps) == {}


def test_cache_caps_keep_most_recent_entries():
    caps = {name: 2 for name in ("live_cache",)}
    entry = {"status": "ok", "items": []}
    decoded = decode_caches({"live_cache": {"a": entry, "b": entry, "c": entry}}, caps)
    assert list(decoded["live_cache"]) == ["b", "c"]


def test_each_cache_codec_applies_its_configured_cap():
    caps = {
        name: 1
        for name in (
            "assistant_cache",
            "live_cache",
            "gym_grade_cache",
            "gym_topic_cache",
            "stage_suggest_cache",
            "methods_review_cache",
        )
    }
    suggestions = [{"question": "First?", "type": "descriptive", "framework": "pico"}]
    review = [{"n": 1, "kind": "leading", "fix": "Clear?", "reason": "Leading"}]
    live = {"status": "skipped", "items": []}
    grade = {"score": 90, "band": "good", "meaning_kept": True, "issues": [], "passed": True}
    sentence = {
        "id": "s",
        "text": "A useful example sentence.",
        "skill": "hedging",
        "difficulty": 1,
        "example": "A useful example sentence.",
    }
    raw = {
        name: {"old": value, "new": value}
        for name, value in {
            "assistant_cache": {"suggestions": [], "dropped": 0},
            "live_cache": live,
            "gym_grade_cache": grade,
            "gym_topic_cache": [sentence] * 10,
            "stage_suggest_cache": suggestions,
            "methods_review_cache": review,
        }.items()
    }
    decoded = decode_caches(raw, caps)
    assert all(list(decoded[name]) == ["new"] for name in caps)


def test_all_six_real_cache_results_survive_encode_decode_and_hit_without_client_calls():
    import json
    from collections import OrderedDict

    from mentor.gym.drill import generate_topic_sentences, grade_paraphrase
    from mentor.methods.review import review_items
    from mentor.stages_work.suggest import suggest_gap_angles
    from mentor.writing.assistant import check_paragraph
    from mentor.writing.live import run_grammar_check

    cfg = load_config()
    caps = {
        name: 10
        for name in (
            "assistant_cache",
            "live_cache",
            "gym_grade_cache",
            "gym_topic_cache",
            "stage_suggest_cache",
            "methods_review_cache",
        )
    }

    class Client:
        def __init__(self, reply):
            self.reply, self.calls = reply, 0

        def complete_json(self, *_args, **_kwargs):
            self.calls += 1
            return self.reply

    values = {}
    checks = []
    cases = [
        (
            "assistant_cache",
            Client('{"items":[{"kind":"grammar","original":"are","fix":"is","reason":"Agreement"}]}'),
            lambda client, cache: check_paragraph(
                client, "This are useful.", ["grammar"], cfg, cache=cache, cache_scope="test"
            ),
        ),
        (
            "live_cache",
            Client('{"items":[]}'),
            lambda client, cache: run_grammar_check(client, "This sentence is complete.", cfg, cache, "test"),
        ),
        (
            "gym_grade_cache",
            Client('{"score":90,"band":"good","meaning_kept":true,"issues":[]}'),
            lambda client, cache: grade_paraphrase(
                client, "We got some data.", "The team collected useful observations.", "English", cfg, cache
            ),
        ),
        (
            "gym_topic_cache",
            Client(
                json.dumps(
                    {
                        "items": [
                            {
                                "text": f"We got data about topic number {i}.",
                                "skill": "vague_words",
                                "difficulty": 2,
                                "example": f"The team collected data for topic number {i}.",
                            }
                            for i in range(10)
                        ]
                    }
                )
            ),
            lambda client, cache: generate_topic_sentences(client, "Education", "Access", cfg, cache),
        ),
        (
            "stage_suggest_cache",
            Client(
                json.dumps(
                    {
                        "angles": [
                            {
                                "angle": "A useful research gap",
                                "gap_type": "knowledge",
                                "how_to_verify": "Compare recent studies",
                            }
                        ]
                    }
                )
            ),
            lambda client, cache: suggest_gap_angles(
                client,
                topic="Literacy",
                field="Education",
                level="Masters",
                main_terms=["reading"],
                language="en",
                cfg=cfg,
                cache=cache,
            ),
        ),
        (
            "methods_review_cache",
            Client(
                json.dumps(
                    {
                        "items": [
                            {
                                "n": 1,
                                "kind": "leading",
                                "fix": '"What is your view?"',
                                "reason": "Leading wording",
                            }
                        ]
                    }
                )
            ),
            lambda client, cache: review_items(client, ["Don't you agree?"], "en", cfg, cache),
        ),
    ]
    for name, client, call in cases:
        source = OrderedDict()
        fresh = call(client, source)
        encoded = encode_caches({name: source}, caps)
        decoded = decode_caches(encoded, caps)[name]
        retry_client = Client("must-not-be-called")
        restored = call(retry_client, decoded)
        if name == "live_cache":
            assert (restored.more_pending, restored.error_key) == (fresh.more_pending, fresh.error_key)
        else:
            assert restored == fresh, name
        assert source and client.calls == 1 and retry_client.calls == 0, name
        values[name] = encoded[name]
        checks.append(name)
    assert len(checks) == 6


def test_every_cache_drops_lists_empty_objects_and_wrong_nested_fields():
    caps = {
        name: 5
        for name in (
            "assistant_cache",
            "live_cache",
            "gym_grade_cache",
            "gym_topic_cache",
            "stage_suggest_cache",
            "methods_review_cache",
        )
    }
    malformed = {name: {"empty": [{}]} for name in caps}
    malformed["assistant_cache"] = {"outer-list": []}
    malformed["gym_grade_cache"] = {"outer-list": []}
    malformed["live_cache"] = {"outer-list": []}
    assert decode_caches(malformed, caps) == {}


def test_each_cache_codec_drops_valid_envelope_with_invalid_nested_enum():
    caps = {
        name: 5 for name in (
            "assistant_cache", "live_cache", "gym_grade_cache", "gym_topic_cache",
            "stage_suggest_cache", "methods_review_cache",
        )
    }
    live_item = {"original": "is is", "replacement": "is", "kind": "mystery", "reason": "Repeated"}
    sentence = {
        "id": "s", "text": "A useful sentence.", "skill": "mystery", "difficulty": 1,
        "example": "A useful sentence.",
    }
    malformed = {
        "assistant_cache": {"bad": {
            "suggestions": [{
                "kind": "mystery", "original": "x", "fix": "y", "reason": "r", "start": 0, "end": 1,
            }],
            "dropped": 0,
        }},
        "live_cache": {"bad": {"status": "ok", "items": [live_item]}},
        "gym_grade_cache": {"bad": {
            "score": 90, "band": "mystery", "meaning_kept": True, "issues": [], "passed": True,
        }},
        "gym_topic_cache": {"bad": [sentence] * 10},
        "stage_suggest_cache": {"bad": [{"question": "Q?", "type": "mystery", "framework": "pico"}]},
        "methods_review_cache": {"bad": [{"n": 1, "kind": "mystery", "fix": "Q?", "reason": "r"}]},
    }
    assert decode_caches(malformed, caps) == {}


def test_nonempty_live_cache_round_trip_produces_compute_marks():
    from mentor.writing.live import compute_marks, sentence_key

    caps = {"live_cache": 5}
    scope, text = "scope", "This is is useful."
    key = sentence_key(scope, text)
    entry = {"status": "ok", "items": [{
        "original": "is is", "replacement": "is", "kind": "grammar", "reason": "Repeated word",
    }]}
    restored = decode_caches(encode_caches({"live_cache": {key: entry}}, caps), caps)

    marks = compute_marks(
        text, restored["live_cache"], scope, ignored=set(), ignore_words=frozenset(), cfg=load_config()
    )
    assert [(mark.kind, mark.original, mark.replacement) for mark in marks] == [("grammar", "is is", "is")]
