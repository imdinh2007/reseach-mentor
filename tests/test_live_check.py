import json
from copy import deepcopy
from dataclasses import replace

import pytest

from mentor.config import MissingAPIKeyError, load_config
from mentor.llm.client import LLMError
from mentor.models import Message, Project
from mentor.writing.assistant import CheckError
from mentor.writing.live import (
    LIVE_SCHEMA,
    LIVE_SYSTEM_INSTRUCTION,
    LiveSession,
    apply_mark,
    build_live_messages,
    carry_over,
    compute_marks,
    handle_live_event,
    parse_live_reply,
    run_grammar_check,
    select_batch,
)
from mentor.writing.sentences import sentence_key, split_sentences


class FakeClient:
    def __init__(self, reply='{"items":[]}'):
        self.reply = reply
        self.calls = []

    def complete_json(self, messages, *, schema, max_tokens):
        self.calls.append((messages, schema, max_tokens))
        return self.reply


@pytest.fixture
def cfg():
    return load_config()


def test_prompt_is_fixed_compact_and_has_only_sentences(cfg):
    sentences = ['The model are useful.', 'Another result is clear.']
    project = Project.new('private project')
    project.details.topic = 'PROJECT SECRET'
    project.memory_summary = 'MEMORY SECRET'
    project.messages.append(Message('user', 'CHAT SECRET', 'topic_gap'))
    messages = build_live_messages(sentences)
    assert len(messages) == 2
    assert messages[0] == {"role": "system", "content": LIVE_SYSTEM_INSTRUCTION}
    assert '"JSON"' in LIVE_SYSTEM_INSTRUCTION or "JSON" in LIVE_SYSTEM_INSTRUCTION
    client = FakeClient()
    state = LiveSession()
    handle_live_event({"type": "check", "seq": 1, "text": ' '.join(sentences)}, state,
                      client_factory=lambda: client, cfg=cfg, scope='deepseek:model',
                      project=project, chat_pending=False)
    recorded = str(client.calls[0][0])
    for secret in ('PROJECT SECRET', 'MEMORY SECRET', 'CHAT SECRET'):
        assert secret not in recorded
    assert len(messages[1]["content"]) + len(LIVE_SYSTEM_INSTRUCTION) <= sum(map(len, sentences)) + 1500
    client = FakeClient()
    run_grammar_check(client, ' '.join(sentences), cfg, {}, 'deepseek:model')
    assert client.calls[0][1] is LIVE_SCHEMA
    assert client.calls[0][2] == cfg.assistant.live_max_tokens


def test_cache_only_rechecks_changed_sentence_and_whitespace_rewrap_is_free(cfg):
    client = FakeClient()
    cache = {}
    scope = 'deepseek:model'
    original = 'First result is clear. Second result is useful. Third result is ready.'
    assert run_grammar_check(client, original, cfg, cache, scope).calls == 1
    assert run_grammar_check(client, original.replace(' ', '  '), cfg, cache, scope).calls == 0
    edited = original.replace('Second result is useful.', 'Second result is relevant.')
    run = run_grammar_check(client, edited, cfg, cache, scope)
    assert run.calls == 1
    assert '[1] Second result is relevant.' in client.calls[-1][0][1]['content']
    assert '[2]' not in client.calls[-1][0][1]['content']
    assert run_grammar_check(client, original, cfg, cache, 'anthropic:model').calls == 1


def test_current_text_sentences_survive_small_lru_while_batches_continue(cfg):
    cfg = replace(cfg, assistant=replace(cfg.assistant, live_cache_entries=1, live_batch_sentences=1))
    text = 'First result is clear. Second result is useful. Third result is ready.'
    client, state, project = FakeClient(), LiveSession(), Project.new('test')
    for sequence in range(1, 4):
        handle_live_event({"type": "check", "seq": sequence, "text": text}, state,
                          client_factory=lambda: client, cfg=cfg, scope='scope',
                          project=project, chat_pending=False)
        assert state.calls == sequence
        assert state.more_pending is (sequence < 3)
    assert len(state.cache) == 3
    handle_live_event({"type": "check", "seq": 4, "text": text}, state,
                      client_factory=lambda: client, cfg=cfg, scope='scope',
                      project=project, chat_pending=False)
    assert state.calls == 3
    assert state.more_pending is False


def test_batch_limits_and_followup_batch(cfg):
    cfg = replace(cfg, assistant=replace(cfg.assistant, live_batch_sentences=20))
    text = ' '.join(f'Result number {index} is useful.' for index in range(25))
    client, cache = FakeClient(), {}
    first = run_grammar_check(client, text, cfg, cache, 'scope')
    assert first.calls == 1 and first.more_pending
    assert sum(line.startswith('[') for line in client.calls[0][0][1]['content'].splitlines()) == 20
    second = run_grammar_check(client, text, cfg, cache, 'scope')
    assert second.calls == 1 and not second.more_pending
    assert sum(line.startswith('[') for line in client.calls[1][0][1]['content'].splitlines()) == 5


def test_total_character_cap_batches_in_text_order(cfg):
    cfg = replace(cfg, assistant=replace(cfg.assistant, live_batch_chars=140, live_batch_sentences=20))
    text = ' '.join(f'Result number {index} remains clear.' for index in range(6))
    cache, client = {}, FakeClient()
    first = run_grammar_check(client, text, cfg, cache, 'scope')
    assert first.calls == 1 and first.more_pending
    lines = [line for line in client.calls[0][0][1]['content'].splitlines() if line.startswith('[')]
    assert len(lines) < 6 and sum(len(line.split('] ', 1)[1]) for line in lines) <= 140


def test_parse_failure_is_cached_and_only_edit_resubmits(cfg):
    client = FakeClient('not json')
    cache = {}
    text = 'This result is very clear.'
    run = run_grammar_check(client, text, cfg, cache, 'scope')
    assert run.error_key == 'live.error.parse'
    assert cache[sentence_key('scope', text)]['status'] == 'failed'
    assert run_grammar_check(client, text, cfg, cache, 'scope').calls == 0
    assert run_grammar_check(client, text.replace('very', 'quite'), cfg, cache, 'scope').calls == 1


def _grammar_item(identifier, original, replacement):
    return {"id": identifier, "original": original, "replacement": replacement,
            "kind": "grammar", "reason": "Agreement"}


def test_parser_recovers_items_numbered_by_item_instead_of_sentence():
    # Real Claude Haiku 5.5 reply (2026-10-30): ids counted items, not sentences.
    sentences = ['Sleep are important.', 'GPA rose in 2021.', 'This effect were larger.']
    parsed = parse_live_reply(json.dumps({"items": [
        _grammar_item(1, "Sleep are", "Sleep is"),
        _grammar_item(2, "effect were", "effect was"),
    ]}), sentences)
    assert [entry.original for entry in parsed[1]] == ['Sleep are']
    assert parsed[2] == []
    assert [entry.replacement for entry in parsed[3]] == ['effect was']
    out_of_range = parse_live_reply(json.dumps({"items": [_grammar_item(9, "effect were", "effect was")]}),
                                    sentences)
    assert [entry.original for entry in out_of_range[3]] == ['effect were']


def test_parser_fallback_drops_ambiguous_and_partial_word_matches(cfg):
    ambiguous = parse_live_reply(json.dumps({"items": [_grammar_item(9, "effect", "result")]}),
                                 ['This effect is new.', 'The effect is large.'])
    assert ambiguous == {1: [], 2: []}
    # "he are" occurs inside "The area"; it must not become "The isa is stable."
    partial = parse_live_reply(json.dumps({"items": [_grammar_item(1, "he are", "he is")]}),
                               ['He are ready.', 'The area is stable.'])
    assert partial == {1: [], 2: []}
    named = parse_live_reply(json.dumps({"items": [_grammar_item(1, "he are", "he is")]}),
                             ['The area he are in.'])
    assert [(entry.original, entry.replacement) for entry in named[1]] == [('he are', 'he is')]
    cache = {sentence_key('scope', 'The area he are in.'): {
        "status": "ok", "items": [{"original": "he are", "replacement": "he is", "kind": "grammar",
                                   "reason": "Agreement"}]}}
    marks = compute_marks('The area he are in.', cache, 'scope', ignored=set(), ignore_words=frozenset(),
                          cfg=cfg)
    assert [(mark.start, mark.end) for mark in marks if mark.kind == 'grammar'] == [(9, 15)]


def test_locate_respects_combining_marks_and_keeps_edge_spaces(cfg):
    decomposed = 'The word a\u0301nh is Vietnamese.'
    parsed = parse_live_reply(json.dumps({"items": [_grammar_item(1, "a", "an")]}),
                              ['A model is useful.', decomposed])
    assert parsed == {1: [], 2: []}
    cache = {sentence_key('scope', decomposed): {"status": "ok", "items": [
        {"original": "a", "replacement": "an", "kind": "grammar", "reason": "Article"}]}}
    marks = compute_marks(decomposed, cache, 'scope', ignored=set(), ignore_words=frozenset(), cfg=cfg)
    assert [mark for mark in marks if mark.kind == 'grammar'] == []
    text = 'We found results . Then we stopped , briefly.'
    sentences = [sentence.text for sentence in split_sentences(text)]
    punctuation = parse_live_reply(json.dumps({"items": [
        {"id": 1, "original": " .", "replacement": ".", "kind": "punctuation", "reason": "Extra space"},
        {"id": 2, "original": " ,", "replacement": ",", "kind": "punctuation", "reason": "Extra space"},
    ]}), sentences)
    assert [(item.original, item.replacement) for index in punctuation for item in punctuation[index]] == [
        (' .', '.'), (' ,', ',')]
    cache = {sentence_key('scope', sentence): {"status": "ok", "items": [
        {"original": item.original, "replacement": item.replacement, "kind": item.kind, "reason": item.reason}
        for item in punctuation[index]]} for index, sentence in enumerate(sentences, 1)}
    marks = [mark for mark in compute_marks(text, cache, 'scope', ignored=set(), ignore_words=frozenset(),
                                            cfg=cfg) if mark.kind == 'punctuation']
    assert [text[mark.start:mark.end] for mark in marks] == [' .', ' ,']
    assert apply_mark(text, marks[0], marks[0].replacement) == 'We found results. Then we stopped , briefly.'


def test_parser_keeps_repeated_word_fix_in_its_valid_sentence():
    sentences = ['This is is useful.', 'The phrase "is is" was printed.']
    reply = json.dumps({"items": [_grammar_item(1, 'is is', 'is')]})

    parsed = parse_live_reply(reply, sentences)

    assert [(item.original, item.replacement) for item in parsed[1]] == [('is is', 'is')]
    assert parsed[2] == []


def test_compute_marks_locates_repeated_word_fix_after_partial_match(cfg):
    sentence = 'This is is useful.'
    text = f'{sentence} The phrase "is is" was printed.'
    key = sentence_key('scope', sentence)
    cache = {key: {"status": "ok", "items": [{
        "original": "is is", "replacement": "is", "kind": "grammar", "reason": "Repeated word",
    }]}}

    marks = compute_marks(text, cache, 'scope', ignored=set(), ignore_words=frozenset(), cfg=cfg)

    grammar = [mark for mark in marks if mark.kind == 'grammar']
    assert [(mark.start, mark.end, text[mark.start:mark.end]) for mark in grammar] == [(5, 10, 'is is')]


def test_parser_drops_invalid_protected_overlapping_and_excess_items():
    sentence = 'Smith (Jones, 2020) found several results and a clear outcome.'
    items = [
        {"id": 1, "original": "found several", "replacement": "found few",
         "kind": "grammar", "reason": "Change number"},
        {"id": 1, "original": "found several", "replacement": "found",
         "kind": "grammar", "reason": "Remove word"},
        {"id": 1, "original": "clear", "replacement": "very clear",
         "kind": "grammar", "reason": "Add emphasis"},
        {"id": 1, "original": "outcome", "replacement": "outcome", "kind": "grammar", "reason": "Same"},
        {"id": True, "original": "found", "replacement": "finds", "kind": "grammar", "reason": "Bad id"},
        {"id": 1, "original": "outcome", "replacement": "result", "kind": "tone", "reason": "Bad kind"},
    ]
    parsed = parse_live_reply('```json\n' + json.dumps({"items": items}) + '\n```', [sentence])
    assert [item.original for item in parsed[1]] == ['found several', 'clear']
    normalized = parse_live_reply(json.dumps({"items": [
        {"id": 1, "original": "found   several", "replacement": "found",
         "kind": "grammar", "reason": "Remove this word"}
    ]}), [sentence])
    assert normalized[1][0].original == 'found several'
    with pytest.raises(CheckError):
        parse_live_reply('{', [sentence])
    with pytest.raises(CheckError):
        parse_live_reply(None, [sentence])
    protected = parse_live_reply(json.dumps({"items": [
        {"id": 1, "original": "(Jones, 2020)", "replacement": "(Smith, 2021)",
         "kind": "grammar", "reason": "Change citation"}
    ]}), [sentence])
    assert protected[1] == []
    rejected = parse_live_reply(json.dumps({"items": [
        {"id": 1, "original": "not present", "replacement": "nowhere",
         "kind": "grammar", "reason": "Missing"},
        {"id": 1, "original": "found", "replacement": "x" * 121, "kind": "grammar", "reason": "Too long"},
        {"id": 1, "original": "found", "replacement": "found a much larger and longer phrase",
         "kind": "grammar", "reason": "Expansion"},
    ]}), [sentence])
    assert rejected[1] == []
    long_sentence = 'This sentence contains many simple words that are surely present in source.'
    too_long = parse_live_reply(json.dumps({"items": [{
        "id": 1, "original": long_sentence[:-1], "replacement": 'Sentence changed',
        "kind": "grammar", "reason": 'Long original',
    }]}), [long_sentence])
    assert too_long[1] == []
    cleaned = parse_live_reply(json.dumps({"items": [{
        "id": 1, "original": "found", "replacement": "finds", "kind": "grammar",
        "reason": "  subject\n agreement\u200b " + "word " * 30,
    }]}), [sentence])
    assert cleaned[1][0].reason.startswith("subject agreement")
    assert len(cleaned[1][0].reason) <= 80
    assert "\n" not in cleaned[1][0].reason
    too_many = [
        {"id": 1, "original": source, "replacement": target, "kind": "grammar", "reason": "Clear fix"}
        for source, target in (("found", "finds"), ("several", "many"), ("results", "findings"),
                               ("clear", "plain"))
    ]
    assert len(parse_live_reply(json.dumps({"items": too_many}), [sentence])[1]) == 3


def test_select_batch_skips_short_and_long_sentences_and_caches_them(cfg):
    cfg = replace(cfg, assistant=replace(cfg.assistant, live_batch_chars=200))
    text = 'Short. This sentence can be sent. ' + ('This is a long word ' * 20)
    from mentor.writing.sentences import split_sentences
    cache = {}
    batch, more, skipped = select_batch(split_sentences(text), cache, 'scope', cfg)
    assert [item.text for item in batch] == ['This sentence can be sent.']
    assert more is False
    assert len(skipped) == 2
    assert all(value['status'] == 'skipped' for value in cache.values())


def test_compute_marks_filters_status_ignores_overlaps_and_caps(cfg):
    text = 'The model are useful and mispelled.'
    sentence = 'The model are useful and mispelled.'
    key = sentence_key('scope', sentence)
    cache = {key: {"status": "ok", "items": [
        {"original": "mispelled", "replacement": "misspelled", "kind": "grammar", "reason": "Word form"},
        {"original": "model are", "replacement": "model is", "kind": "grammar", "reason": "Agreement"},
    ]}}
    marks = compute_marks(text, cache, 'scope', ignored=set(), ignore_words=frozenset(), cfg=cfg)
    assert [mark.kind for mark in marks] == ['grammar', 'spelling']
    spelling = next(mark for mark in marks if mark.kind == 'spelling')
    ignored = {f"grammar|{key}|model are|model is"}
    marks = compute_marks(text, cache, 'scope', ignored=ignored, ignore_words=frozenset(), cfg=cfg)
    assert not any(mark.kind == 'grammar' for mark in marks)
    one_mark_cfg = replace(cfg, assistant=replace(cfg.assistant, live_max_marks=1))
    assert len(compute_marks(text, cache, 'scope', ignored=set(), ignore_words=frozenset(),
                             cfg=one_mark_cfg)) == 1
    assert spelling.start == text.index('mispelled')


def test_compute_marks_uses_the_real_end_of_a_normalized_span(cfg):
    text = 'The model   are useful.'
    key = sentence_key('scope', text)
    cache = {key: {"status": "ok", "items": [{
        "original": "model are", "replacement": "model is", "kind": "grammar", "reason": "Agreement",
    }]}}
    mark = next(item for item in compute_marks(text, cache, 'scope', ignored=set(),
                                                ignore_words=frozenset(), cfg=cfg)
                if item.kind == 'grammar')
    assert text[mark.start:mark.end] == 'model   are'


def test_failed_and_skipped_cache_entries_never_make_grammar_marks(cfg):
    text = 'The model are useful.'
    key = sentence_key('scope', text)
    for status in ('failed', 'skipped'):
        cache = {key: {"status": status, "items": [{
            "original": "model are", "replacement": "model is", "kind": "grammar", "reason": "Agreement",
        }]}}
        assert not compute_marks(text, cache, 'scope', ignored=set(), ignore_words=frozenset(), cfg=cfg)


def test_identical_sentence_occurrences_get_distinct_mark_ids(cfg):
    sentence = 'This model are useful.'
    text = f'{sentence} {sentence}'
    key = sentence_key('scope', sentence)
    cache = {key: {"status": "ok", "items": [{
        "original": "model are", "replacement": "model is", "kind": "grammar", "reason": "Agreement"
    }]}}
    marks = compute_marks(text, cache, 'scope', ignored=set(), ignore_words=frozenset(), cfg=cfg)
    grammar = [mark for mark in marks if mark.kind == 'grammar']
    assert len(grammar) == 2
    assert grammar[0].id != grammar[1].id


def test_live_event_accept_ignore_add_word_and_failures_are_bounded(cfg):
    text = 'The model are useful and mispelled.'
    project = Project.new('test')
    state = LiveSession(text=text)
    grammar_reply = json.dumps({"items": [{
        "id": 1, "original": "model are", "replacement": "model is",
        "kind": "grammar", "reason": "Subject agreement"
    }]})
    client = FakeClient(grammar_reply)
    def factory():
        return client
    handle_live_event({"type": "check", "seq": 1, "text": text}, state, client_factory=factory,
                      cfg=cfg, scope='deepseek:model', project=project, chat_pending=False)
    assert state.calls == 1
    marks = compute_marks(text, state.cache, 'deepseek:model', ignored=state.ignored,
                          ignore_words=frozenset(state.ignored_words), cfg=cfg)
    grammar = next(mark for mark in marks if mark.kind == 'grammar')
    changed = text.replace('model are', 'model is')
    handle_live_event({"type": "accept", "seq": 2, "text": changed, "mark_id": grammar.id,
                       "replacement": grammar.replacement}, state, client_factory=factory,
                      cfg=cfg, scope='deepseek:model', project=project, chat_pending=False)
    assert state.text == changed
    assert run_grammar_check(client, changed, cfg, state.cache, 'deepseek:model').calls == 0
    updated_marks = compute_marks(
        changed, state.cache, 'deepseek:model', ignored=state.ignored,
        ignore_words=frozenset(state.ignored_words), cfg=cfg,
    )
    spelling = next(mark for mark in updated_marks if mark.kind == 'spelling')
    handle_live_event(
        {"type": "add_word", "seq": 3, "text": changed, "word": spelling.original}, state,
        client_factory=factory, cfg=cfg, scope='deepseek:model', project=project, chat_pending=False,
    )
    assert spelling.original.lower() in project.spelling_dictionary
    assert not any(mark.kind == 'spelling' for mark in compute_marks(
        changed, state.cache, 'deepseek:model', ignored=state.ignored,
        ignore_words=frozenset(state.ignored_words), cfg=cfg))
    before = state.text
    handle_live_event(
        {"type": "check", "seq": 3, "text": 'different words entirely.'}, state,
        client_factory=factory, cfg=cfg, scope='deepseek:model', project=project, chat_pending=False,
    )
    assert state.text == before


def test_accepting_duplicate_sentence_keeps_old_and_new_cache_entries(cfg):
    sentence = 'The model are useful.'
    old_text = f'{sentence} {sentence}'
    scope = 'scope'
    key = sentence_key(scope, sentence)
    entry = {"status": "ok", "items": [{
        "original": "model are", "replacement": "model is", "kind": "grammar", "reason": "Agreement",
    }]}
    cache = {"unrelated": {"status": "ok", "items": []}, key: entry}
    marks = compute_marks(old_text, cache, scope, ignored=set(), ignore_words=frozenset(), cfg=cfg)
    target = [mark for mark in marks if mark.kind == 'grammar'][1]
    new_text = old_text[:target.start] + target.replacement + old_text[target.end:]
    carry_over(cache, scope, old_text, new_text, target, limit=2)
    new_sentence = split_sentences(new_text)[1]
    new_key = sentence_key(scope, new_sentence.text)
    assert key in cache and new_key in cache
    assert len(cache) <= 2


def test_accept_carries_normalized_remaining_item_after_whitespace_rewrap(cfg):
    scope = 'scope'
    old_text = 'The model are useful and result   show clearly.'
    sentence = split_sentences(old_text)[0]
    key = sentence_key(scope, sentence.text)
    cache = {key: {"status": "ok", "items": [
        {"original": "model are", "replacement": "model is", "kind": "grammar", "reason": "Agreement"},
        {"original": "result show", "replacement": "results show", "kind": "grammar", "reason": "Number"},
    ]}}
    marks = compute_marks(old_text, cache, scope, ignored=set(), ignore_words=frozenset(), cfg=cfg)
    accepted = next(mark for mark in marks if mark.original == 'model are')
    new_text = apply_mark(old_text, accepted, accepted.replacement)
    carry_over(cache, scope, old_text, new_text, accepted, cfg.assistant.live_cache_entries)
    remaining = compute_marks(new_text, cache, scope, ignored=set(), ignore_words=frozenset(), cfg=cfg)
    assert any(mark.original == 'result   show' for mark in remaining)


def test_accepting_a_full_stop_carries_items_into_both_new_sentences(cfg):
    scope = 'scope'
    text = 'The model are useful we found that students was late.'
    reply = json.dumps({"items": [
        {"id": 1, "original": "useful we", "replacement": "useful. We", "kind": "punctuation",
         "reason": "Run-on sentence"},
        {"id": 1, "original": "model are", "replacement": "model is", "kind": "grammar",
         "reason": "Agreement"},
        {"id": 1, "original": "students was", "replacement": "students were", "kind": "grammar",
         "reason": "Plural agreement"},
    ]})
    state, project, client = LiveSession(), Project.new('x'), FakeClient(reply)
    handle_live_event({"type": "check", "seq": 1, "text": text}, state, client_factory=lambda: client,
                      cfg=cfg, scope=scope, project=project, chat_pending=False)
    marks = compute_marks(text, state.cache, scope, ignored=set(), ignore_words=frozenset(), cfg=cfg)
    stop = next(mark for mark in marks if mark.kind == 'punctuation')
    new_text = apply_mark(text, stop, stop.replacement)
    handle_live_event({"type": "accept", "seq": 2, "text": new_text, "mark_id": stop.id,
                       "replacement": stop.replacement}, state, client_factory=lambda: client,
                      cfg=cfg, scope=scope, project=project, chat_pending=False)
    remaining = compute_marks(new_text, state.cache, scope, ignored=set(), ignore_words=frozenset(), cfg=cfg)
    assert {mark.original for mark in remaining if mark.kind == 'grammar'} == {'model are', 'students was'}
    handle_live_event({"type": "check", "seq": 3, "text": new_text}, state, client_factory=lambda: client,
                      cfg=cfg, scope=scope, project=project, chat_pending=False)
    assert len(client.calls) == 1


def test_full_stop_split_into_identical_sentences_keeps_carried_items(cfg):
    scope = 'scope'
    text = 'The model are useful the model are useful.'
    reply = json.dumps({"items": [
        {"id": 1, "original": "useful the", "replacement": "useful. The", "kind": "punctuation",
         "reason": "Run-on sentence"},
        {"id": 1, "original": "model are", "replacement": "model is", "kind": "grammar",
         "reason": "Agreement"},
    ]})
    state, project, client = LiveSession(), Project.new('x'), FakeClient(reply)
    handle_live_event({"type": "check", "seq": 1, "text": text}, state, client_factory=lambda: client,
                      cfg=cfg, scope=scope, project=project, chat_pending=False)
    marks = compute_marks(text, state.cache, scope, ignored=set(), ignore_words=frozenset(), cfg=cfg)
    stop = next(mark for mark in marks if mark.kind == 'punctuation')
    new_text = apply_mark(text, stop, stop.replacement)
    handle_live_event({"type": "accept", "seq": 2, "text": new_text, "mark_id": stop.id,
                       "replacement": stop.replacement}, state, client_factory=lambda: client,
                      cfg=cfg, scope=scope, project=project, chat_pending=False)
    remaining = compute_marks(new_text, state.cache, scope, ignored=set(), ignore_words=frozenset(), cfg=cfg)
    assert [mark.original for mark in remaining if mark.kind == 'grammar'] == ['model are', 'model are']
    handle_live_event({"type": "check", "seq": 3, "text": new_text}, state, client_factory=lambda: client,
                      cfg=cfg, scope=scope, project=project, chat_pending=False)
    assert len(client.calls) == 1


def test_missing_key_and_chat_pending_make_no_calls(cfg):
    state, project = LiveSession(), Project.new('x')
    text = 'One complete sentence here.'
    def factory():
        raise MissingAPIKeyError('DEEPSEEK_API_KEY')
    handle_live_event({"type": "check", "seq": 1, "text": text}, state, client_factory=factory,
                      cfg=cfg, scope='deepseek:model', project=project, chat_pending=False)
    assert state.status is None and state.calls == 0
    state = LiveSession()
    handle_live_event({"type": "check", "seq": 1, "text": text}, state, client_factory=factory,
                      cfg=cfg, scope='deepseek:model', project=project, chat_pending=True)
    assert state.status == 'waiting_chat' and state.calls == 0


def test_llm_error_leaves_cache_empty(cfg):
    class Broken(FakeClient):
        def complete_json(self, *args, **kwargs):
            raise LLMError('error.timeout')
    cache = {}
    run = run_grammar_check(Broken(), 'One complete sentence here.', cfg, cache, 'scope')
    assert run.error_key == 'error.timeout' and not cache


def test_successful_ignore_removes_grammar_mark_and_keeps_it_gone(cfg):
    text = 'The model are useful.'
    project, state = Project.new('x'), LiveSession(text='The model are useful.')
    client = FakeClient(json.dumps({"items": [{
        "id": 1, "original": "model are", "replacement": "model is",
        "kind": "grammar", "reason": "Subject agreement",
    }]}))
    handle_live_event({"type": "check", "seq": 1, "text": text}, state,
                      client_factory=lambda: client, cfg=cfg, scope='scope', project=project,
                      chat_pending=False)
    mark = next(item for item in compute_marks(text, state.cache, 'scope', ignored=state.ignored,
                                                ignore_words=frozenset(), cfg=cfg)
                if item.kind == 'grammar')
    handle_live_event({"type": "ignore", "seq": 2, "text": text, "mark_id": mark.id}, state,
                      client_factory=lambda: client, cfg=cfg, scope='scope', project=project,
                      chat_pending=False)
    assert not compute_marks(text, state.cache, 'scope', ignored=state.ignored,
                             ignore_words=frozenset(), cfg=cfg)
    assert state.calls == 1


def test_invalid_events_are_ignored_without_mutating_state(cfg):
    text = 'The model are useful.'
    state, project = LiveSession(text=text, last_seq=4), Project.new('x')
    before = deepcopy(state)

    def forbidden_factory():
        raise AssertionError('invalid browser event must not reach the client')

    bad_events = [
        {"type": "unknown", "seq": 5, "text": text},
        {"type": "check", "seq": True, "text": text},
        {"type": "check", "seq": 4, "text": text},
        {"type": "accept", "seq": 5, "text": text, "mark_id": "badg", "replacement": "is"},
        {"type": "add_word", "seq": 5, "text": text, "word": "bad word"},
        {"type": "ignore", "seq": 5, "text": text, "mark_id": "UPPER"},
    ]
    for event in bad_events:
        handle_live_event(event, state, client_factory=forbidden_factory, cfg=cfg,
                          scope='deepseek:model', project=project, chat_pending=False)
    assert state == before

    # The browser already changed the text, so an unoffered Accept synchronizes it.
    cached = json.dumps({"items": [{
        "id": 1, "original": "model are", "replacement": "model is",
        "kind": "grammar", "reason": "Subject agreement",
    }]})
    client = FakeClient(cached)
    run_grammar_check(client, text, cfg, state.cache, 'deepseek:model')
    marks = compute_marks(
        text, state.cache, 'deepseek:model', ignored=set(), ignore_words=frozenset(), cfg=cfg,
    )
    marked = marks[0]
    event = {"type": "accept", "seq": 5, "text": text.replace("are", "was"),
             "mark_id": marked.id, "replacement": "was"}
    def factory():
        return client
    handle_live_event(event, state, client_factory=factory, cfg=cfg,
                      scope='deepseek:model', project=project, chat_pending=False)
    assert state.text == event['text'] and state.last_seq == 5 and state.calls == 0


def test_accept_with_unknown_mark_id_synchronizes_browser_text(cfg):
    old_text = 'The model are useful.'
    changed = 'The model is useful.'
    state, project = LiveSession(text=old_text), Project.new('x')
    handle_live_event({"type": "accept", "seq": 1, "text": changed,
                       "mark_id": "deadbeef1234", "replacement": "is"}, state,
                      client_factory=lambda: None, cfg=cfg, scope='scope', project=project,
                      chat_pending=False)
    assert state.text == changed and state.last_seq == 1 and state.calls == 0


def test_non_string_event_types_are_ignored(cfg):
    state, project = LiveSession(text='One complete sentence.'), Project.new('x')
    before = deepcopy(state)
    for event_type in ([], {}):
        handle_live_event({"type": event_type, "seq": 1, "text": state.text}, state,
                          client_factory=lambda: None, cfg=cfg, scope='scope', project=project,
                          chat_pending=False)
        assert state == before


def test_sync_truncates_oversize_text_and_removes_controls(cfg):
    state, project = LiveSession(), Project.new('x')
    prefix = 'a' * (cfg.assistant.max_paragraph_chars - 1)
    value = prefix + '\u200b\x00z'
    handle_live_event({"type": "sync", "seq": 1, "text": value}, state,
                      client_factory=lambda: None, cfg=cfg, scope='scope', project=project,
                      chat_pending=False)
    assert state.text == prefix
