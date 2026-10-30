import time

from mentor.writing.spelling import _academic_words, find_spelling_issues


def test_misspelling_positions_candidates_and_limit():
    text = 'Teh result was mispelled, and a seconnd word.'
    issues = find_spelling_issues(text, limit=2)
    assert [text[item.start:item.end] for item in issues] == ['Teh', 'mispelled']
    assert 'The' in issues[0].candidates
    assert all(item.candidates for item in issues)
    assert len(find_spelling_issues(text, limit=1)) == 1


def test_spelling_skips_names_acronyms_digits_quotes_urls_citations_and_ignore_words():
    text = (
        'This is a mispelled token. MispelledName and NASA use v2. '
        'See (Smyth, 2020), [3], https://bad.example/mispelled, and "mispelled quote".'
    )
    found = find_spelling_issues(text, limit=20, ignore_words=frozenset({'mispelled'}))
    assert found == []
    found = find_spelling_issues(text, limit=20)
    assert [item.word for item in found] == ['mispelled']


def test_spelling_accepts_contractions_possessives_british_forms_prefixes_and_academic_words():
    text = (
        "Don't change the model's colour; dataset's preprocessing and nonlinear analyses use metadata online."
    )
    assert find_spelling_issues(text, limit=20) == []
    assert 'dataset' in _academic_words()


def test_ignored_word_also_suppresses_its_possessive_stem():
    text = "The blorptastic's result is useful."
    assert find_spelling_issues(text, limit=10, ignore_words=frozenset({'blorptastic'})) == []


def test_hyphen_part_candidates_preserve_the_full_word():
    text = 'The result is cross-sectonal.'
    found = find_spelling_issues(text, limit=5)
    assert [item.word for item in found] == ['sectonal']
    assert found[0].candidates


def test_hyphen_parts_use_short_word_british_prefix_and_dictionary_rules():
    text = 'Use co-author, well-organised e-mail, and preprocessed data.'
    assert find_spelling_issues(text, limit=10) == []
    ignored = find_spelling_issues('A well-sectonal result.', limit=10, ignore_words=frozenset({'sectonal'}))
    assert ignored == []


def test_double_quoted_text_across_rewrapped_lines_is_ignored():
    assert find_spelling_issues('The quote says "mispelled\nmaterial here" clearly.', limit=10) == []


def test_realistic_paragraph_is_fast_after_warmup():
    paragraph = (
        'This study evaluates a reproducible workflow for multimodal datasets. '
        'The proposed method compares benchmark results across longitudinal cohorts. '
    ) * 14
    find_spelling_issues(paragraph, limit=40)
    start = time.perf_counter()
    find_spelling_issues(paragraph, limit=40)
    assert time.perf_counter() - start < 1
