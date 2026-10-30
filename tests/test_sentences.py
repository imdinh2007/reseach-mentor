from mentor.writing.sentences import sentence_key, split_sentences


def test_sentence_offsets_round_trip_and_endings():
    source = 'The first works. “Another works!” (A third works?)\n\nLast one.'
    sentences = split_sentences(source)
    assert [item.text for item in sentences] == [
        'The first works.', '“Another works!”', '(A third works?)', 'Last one.'
    ]
    assert all(source[item.start:item.end] == item.text for item in sentences)


def test_sentence_splitter_keeps_decimals_abbreviations_initials_and_citations():
    text = (
        'The value is 3.5. For e.g. this example, use i.e. the first method. '
        'Smith et al. found it, etc. J. Smith cited Fig. 2 and Eq. 4. '
        'Dr. Jones compared vs. controls; approx. 5 were used (Smith et al., 2020). Next.'
    )
    values = [item.text for item in split_sentences(text)]
    assert values[0] == 'The value is 3.5.'
    assert values[1].startswith('For e.g. this example')
    assert values[2].startswith('Smith et al. found it')
    assert values[-1] == 'Next.'


def test_sentence_key_normalizes_whitespace_and_scopes_provider():
    assert sentence_key('deepseek:model', 'A   sentence\n here.') == sentence_key(
        'deepseek:model', 'A sentence here.'
    )
    assert sentence_key('deepseek:model', 'A sentence here.') != sentence_key(
        'anthropic:model', 'A sentence here.'
    )


def test_al_abbreviation_requires_a_complete_token():
    assert [item.text for item in split_sentences('A critical. Experimental results follow.') ] == [
        'A critical.', 'Experimental results follow.'
    ]
