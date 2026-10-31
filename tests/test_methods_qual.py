import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

from mentor.config import load_config
from mentor.files.extract import extract_text
from mentor.methods.content import load_interview_bank
from mentor.methods.qual import (
    agreement,
    apply_replacements,
    co_occurrence,
    code_frequency,
    codebook_from_csv,
    codebook_to_csv,
    codings_from_csv,
    codings_to_csv,
    cohen_kappa,
    estimate_minutes,
    find_identifiers,
    kappa_from_counts,
    lint_question,
    markdown_escape,
    quotes_by_theme_markdown,
    ranked_disagreement_groups,
    saturation,
    segment,
    segments_to_csv,
)


@pytest.mark.parametrize(
    "value,kind",
    [
        ("person+tag@example.edu", "email"),
        ("x@y.sub.example.edu", "email"),
        ("https://example.edu/path?q=x.", "url"),
        ("www.example.com/page)", "url"),
        ("example.edu/page,", "url"),
        ("+84 912 345 678", "phone"),
        ("0912 345 678", "phone"),
        ("0912-345-678", "phone"),
        ("0912345678", "phone"),
        ("(028) 3822 1234", "phone"),
        ("+1 (415) 555-0100", "phone"),
        ("415.555.0100", "phone"),
        ("+44 20 7946 0958", "phone"),
        ("SV2023001", "id_number"),
        ("012345678901", "id_number"),
    ],
)
def test_identifier_positive_fixtures(value, kind):
    flags = find_identifiers("Contact: " + value)
    assert any(f.kind == kind and f.text == value.rstrip(".,;:)") for f in flags)


@pytest.mark.parametrize(
    "value",
    [
        "2024-05-01",
        "01/05/2024",
        "10:30",
        "2024",
        "75%",
        "3.14159",
        "[00:12:31]",
        "I think this is useful.",
        "The first result is clear.",
        "Monday was busy.",
        "A participant answered.",
    ],
)
def test_identifier_negative_fixtures(value):
    assert not [f for f in find_identifiers(value) if f.kind in {"phone", "id_number", "name"}]


def test_vietnamese_names_replacement_consistency_and_right_to_left_spans():
    text = "Lan: Nguyễn Văn An called Nguyễn Văn An at a@example.edu."
    flags = find_identifiers(text)
    assert any(f.kind == "name" and f.text == "Lan" for f in flags)
    assert any(f.kind == "name" and f.text == "Nguyễn Văn An" for f in flags)
    replaced = apply_replacements(text, flags, {})
    assert replaced.count("[P1]") == 1
    assert replaced.count("[P2]") == 2
    assert "a@example.edu" not in replaced


def test_speaker_sentence_starts_and_generated_placeholders_are_excluded_and_idempotent():
    assert find_identifiers("P1: Lan arrived.\nP2: Lan left.") == []
    text = "Contact [Email] at [Org] by [Phone]."
    assert find_identifiers(text) == []
    replaced = apply_replacements(text, find_identifiers(text), {})
    assert apply_replacements(replaced, find_identifiers(replaced), {}) == replaced


def test_placeholder_overlaps_are_removed_before_mid_sentence_name_repetition():
    text = "Contact [Email] at [Org] by [Phone]. I met Email."
    flags = find_identifiers(text)
    assert [(flag.kind, flag.text) for flag in flags] == [("name", "Email")]
    anonymised = apply_replacements(text, flags, {})
    assert anonymised == "Contact [Email] at [Org] by [Phone]. I met [P1]."
    assert "[[" not in anonymised


def test_hard_identifier_takes_precedence_over_overlapping_name_span():
    text = "I met Dr Lan@example.com."
    flags = find_identifiers(text)
    assert [(flag.kind, flag.text) for flag in flags] == [("email", "Lan@example.com")]
    assert apply_replacements(text, flags, {}) == "I met Dr [Email]."


def test_transcript_extraction_uses_its_own_cap_and_preserves_tail_until_that_cap():
    cfg = load_config()
    cfg = replace(cfg, context=replace(cfg.context, max_upload_chars=100))
    text = "x" * 45_000 + "END_MARKER"
    extracted = extract_text("transcript.txt", text.encode(), cfg, max_chars=60_000)
    assert not extracted.truncated
    assert extracted.text.endswith("END_MARKER")
    too_long = extract_text("transcript.txt", (text + "y" * 20_000).encode(), cfg, max_chars=50_000)
    assert too_long.truncated and len(too_long.text) <= 50_000


def test_anonymiser_repeated_sentence_probe_runs_under_half_second():
    text = "I met Lan. " * 10_000
    started = time.perf_counter()
    find_identifiers(text)
    assert time.perf_counter() - started < 0.5


def test_segmenter_paragraph_speaker_continuations_preamble_and_fallback():
    assert [x.text for x in segment("One\n\nTwo", "paragraph").segments] == ["One", "Two"]
    turns = segment("preamble\n[00:01:23] Interviewer: Hello\ncontinued\n00:02:10 P1: Hi", "speaker")
    assert not turns.fell_back
    assert [x.speaker for x in turns.segments] == ["", "Interviewer", "P1"]
    assert turns.segments[1].text == "Hello\ncontinued"
    fallback = segment("Just a paragraph", "speaker")
    assert fallback.fell_back and len(fallback.segments) == 1


def test_code_views_frequency_cooccurrence_saturation():
    transcripts = [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]
    codebook = [{"id": "x", "name": "X"}, {"id": "y", "name": "Y"}]
    codings = [
        {"transcript_id": "a", "segment": 0, "code_ids": ["x", "y"]},
        {"transcript_id": "a", "segment": 1, "code_ids": ["x"]},
        {"transcript_id": "b", "segment": 0, "code_ids": ["y"]},
    ]
    f = code_frequency(transcripts, codings, codebook)
    assert f["x"]["by_transcript"] == {"A": 2, "B": 0} and f["y"]["transcripts"] == 2
    assert co_occurrence(codings, codebook) == {"x": {"x": 2, "y": 1}, "y": {"x": 1, "y": 2}}
    assert [x["new_count"] for x in saturation(transcripts, codings)] == [2, 0]
    assert [x["cumulative"] for x in saturation(transcripts, codings)] == [2, 2]


@pytest.mark.parametrize(
    "counts,po,pe,k",
    [
        ((20, 5, 10, 15), 0.70, 0.50, 0.40),
        ((45, 15, 25, 15), 0.60, 0.54, 0.1304),
        ((25, 35, 5, 35), 0.60, 0.46, 0.2593),
    ],
)
def test_kappa_reference_fixtures(counts, po, pe, k):
    yy, yn, ny, nn = counts
    a = [True] * yy + [True] * yn + [False] * ny + [False] * nn
    b = [True] * yy + [False] * yn + [True] * ny + [False] * nn
    result = cohen_kappa(a, b)
    assert result.po == pytest.approx(po)
    assert result.pe == pytest.approx(pe)
    assert result.kappa == pytest.approx(k, abs=1e-4)
    assert kappa_from_counts(*counts) == result


def test_kappa_undefined_and_agreement_universe_uses_second_coder_segments():
    assert cohen_kappa([True, True], [True, True]).kappa is None
    transcripts = [{"id": "t", "name": "T", "text": "One\n\nTwo", "segment_mode": "paragraph"}]
    codes = [{"id": "c", "name": "Code"}]
    result = agreement([], [{"transcript_id": "t", "segment": 1, "code_ids": []}], transcripts, codes)
    assert result["overall"].n == 2
    assert result["overall"].po == 1


def test_disagreements_are_ranked_by_code_with_representative_refs():
    rows = [
        {"code_id": "few", "segment": index} for index in range(2)
    ] + [{"code_id": "many", "segment": index} for index in range(8)]
    ranked = ranked_disagreement_groups(rows, references_per_code=3)
    assert [(row["code_id"], row["count"]) for row in ranked] == [("many", 8), ("few", 2)]
    assert len(ranked[0]["references"]) == 3


def test_agreement_uses_bounded_disagreement_examples_and_complete_counts():
    transcripts = [
        {
            "id": "t",
            "name": "T",
            "text": "\n\n".join(f"S{i}" for i in range(20)),
            "segment_mode": "paragraph",
        }
    ]
    codebook = [{"id": "c", "name": "C"}]
    theirs = [{"transcript_id": "t", "segment": i, "code_ids": []} for i in range(20)]
    mine = [{"transcript_id": "t", "segment": i, "code_ids": ["c"]} for i in range(20)]
    result = agreement(mine, theirs, transcripts, codebook)
    assert result["disagreement_counts"] == {"c": 20}
    assert len(result["disagreements"]) == 5
    ranked = ranked_disagreement_groups(
        result["disagreements"], counts=result["disagreement_counts"]
    )
    assert ranked[0]["count"] == 20


def test_codebook_import_normalizes_names_skips_blanks_and_reports_duplicates():
    cfg = SimpleNamespace(methods=SimpleNamespace(max_codebook_bytes=10000, max_codes=20, note_chars=2000))
    data = (
        b"name,definition,include,exclude,example\n"
        b'"  Code   Name "," keep  spacing ",i,e,x\n'
        b'"Code Name",d,i,e,x\n'
        b'"   ",d,i,e,x\n'
        b'"Existing",d,i,e,x\n'
    )
    rows, report = codebook_from_csv(data, cfg, existing=["Existing"])
    assert [row["name"] for row in rows] == ["Code Name"]
    assert rows[0]["definition"] == " keep  spacing "
    assert report["duplicate_count"] == 2
    assert report["skipped"] == 1


def test_theme_export_uses_vietnamese_code_and_segment_labels():
    quote = quotes_by_theme_markdown(
        [{"name": "Theme", "definition": "", "code_ids": ["c"]}],
        [{"id": "c", "name": "Code"}],
        [{"id": "t", "name": "Transcript", "text": "Quote", "segment_mode": "paragraph"}],
        [{"transcript_id": "t", "segment": 0, "code_ids": ["c"]}],
        "vi",
    )
    assert "Mã: Code" in quote and "đoạn 1" in quote


def test_codebook_csv_round_trip_formula_escape_and_csv_quoting():
    codes = [
        {
            "name": "=alpha",
            "definition": 'line one, "quoted"\nline two',
            "include": "Tiếng Việt",
            "exclude": "no",
            "example": "x",
        }
    ]
    data = codebook_to_csv(codes).encode()
    cfg = SimpleNamespace(methods=SimpleNamespace(max_codebook_bytes=10000, max_codes=20, note_chars=2000))
    restored, report = codebook_from_csv(data, cfg)
    assert report["error"] == ""
    assert restored == codes
    assert codebook_from_csv(b"wrong,header\n", cfg)[1]["error"] == "header"
    assert codebook_from_csv(b"x" * 10001, cfg)[1]["error"] == "too_large"
    duplicates, report = codebook_from_csv(data, cfg, existing=[{"name": "=ALPHA"}])
    assert duplicates == [] and report["duplicates"] == ["=alpha"]


def test_second_coder_csv_parse_reports_unknown_values_and_exports_segments():
    cfg = SimpleNamespace(methods=SimpleNamespace(max_coding_rows=10))
    transcripts = [{"id": "t", "name": "Interview", "text": "First\n\nSecond", "segment_mode": "paragraph"}]
    codebook = [{"id": "c", "name": "Context"}]
    csv_data = (
        b"transcript,segment,code\nInterview,1,Context\nMissing,1,Context\n"
        b"Interview,9,Context\nInterview,2,Unknown\n"
    )
    rows, report = codings_from_csv(csv_data, transcripts, codebook, cfg)
    assert rows == [{"transcript_id": "t", "segment": 0, "code_ids": ["c"]}]
    assert report["unknown_transcripts"]["count"] == 1
    assert report["unknown_segments"]["count"] == 1
    assert report["unknown_codes"]["count"] == 1
    assert "Interview,1,Context" in codings_to_csv(transcripts, rows, codebook)
    assert "transcript,segment,speaker,text" in segments_to_csv(transcripts)


def test_guide_linter_bank_questions_are_clean_and_timing_estimates():
    assert "closed" in {x.kind for x in lint_question("Do you use this service?")}
    assert "leading" in {x.kind for x in lint_question("Wouldn't you agree this is helpful?")}
    assert "double_barrelled" in {
        x.kind for x in lint_question("What changed and how did you respond to it?")
    }
    assert "why" in {x.kind for x in lint_question("Why did you leave?")}
    assert "jargon" in {x.kind for x in lint_question("How does API affect your work?")}
    assert "too_long" in {x.kind for x in lint_question("Please " + "describe " * 31)}
    bank = load_interview_bank()
    for purpose in bank["purposes"].values():
        for section, questions in purpose.items():
            for question in questions:
                assert not lint_question(question["en"], section), question["en"]
    assert estimate_minutes([{"section": "opening"}, {"section": "main"}], "interview") == (5, 10)


def test_names_respect_greetings_speaker_labels_sentence_boundaries_and_existing_placeholders():
    text = "Hello Lan, welcome.\nP1: hello\nLan: yes\nĐỗ Đức Anh arrived.\nSee https://example.edu/page"
    flags = find_identifiers(text)
    names = [flag.text for flag in flags if flag.kind == "name"]
    assert "Lan" in names and "Đỗ Đức Anh" not in names
    assert "Hello Lan" not in names and "See" not in names
    replaced = apply_replacements(text, flags, {})
    assert "[P2]: yes" in replaced and "Hello [P2]" in replaced
    assert "[P2]" in replaced  # Existing P1 is reserved.


def test_sentence_start_name_requires_a_mid_sentence_occurrence():
    first = find_identifiers("Lan arrived. Lan left.")
    second = find_identifiers("Lan arrived. I met Lan.")
    assert not [flag for flag in first if flag.kind == "name"]
    assert [flag.text for flag in second if flag.kind == "name"] == ["Lan", "Lan"]


def test_csv_escape_is_reversible_for_all_formula_prefixes_and_whitespace():
    values = ["=alpha", "'=alpha", "+cmd", "-cmd", "@cmd", "\tlead", "\rlead", "  keep  "]
    codes = [
        {"name": value, "definition": "", "include": "", "exclude": "", "example": ""} for value in values
    ]
    cfg = SimpleNamespace(methods=SimpleNamespace(max_codebook_bytes=10000, max_codes=20, note_chars=2000))
    restored, report = codebook_from_csv(codebook_to_csv(codes).encode(), cfg)
    assert not report["error"]
    expected = list(dict.fromkeys(value.strip() for value in values))
    assert [row["name"] for row in restored] == expected


def test_second_coder_handles_missing_segment_and_precomputes_segmentation(monkeypatch):
    import mentor.methods.qual as qual

    calls = 0
    original = qual.segment

    def counted(text, mode):
        nonlocal calls
        calls += 1
        return original(text, mode)

    monkeypatch.setattr(qual, "segment", counted)
    cfg = SimpleNamespace(methods=SimpleNamespace(max_coding_rows=10, max_codebook_bytes=10000))
    transcripts = [{"id": "t", "name": "Interview", "text": "First\n\nSecond", "segment_mode": "paragraph"}]
    codes = [{"id": "c", "name": "Code"}]
    rows, report = codings_from_csv(
        b"transcript,segment,code\nInterview,,Code\nInterview,1,Code\nInterview,2,Code\n",
        transcripts,
        codes,
        cfg,
    )
    assert len(rows) == 2 and report["unknown_segments"]["count"] == 1
    assert calls == 1


def test_coding_csv_escapes_formula_cells_and_import_rejects_oversized_upload():
    transcript = {"id": "t", "name": "=Interview", "text": "=private", "segment_mode": "paragraph"}
    code = {"id": "c", "name": "+Code"}
    exported = codings_to_csv([transcript], [{"transcript_id": "t", "segment": 0, "code_ids": ["c"]}], [code])
    assert "'=Interview" in exported and "'+Code" in exported
    assert "'=private" in segments_to_csv([transcript])
    round_trip_cfg = SimpleNamespace(methods=SimpleNamespace(max_coding_rows=10, max_codebook_bytes=10000))
    imported, report = codings_from_csv(exported.encode(), [transcript], [code], round_trip_cfg)
    assert not report["error"] and imported[0]["code_ids"] == ["c"]
    cfg = SimpleNamespace(methods=SimpleNamespace(max_coding_rows=10, max_codebook_bytes=10))
    _, report = codings_from_csv(b"x" * 11, [transcript], [code], cfg)
    assert report["error"] == "too_large"


def test_csv_imports_handle_undefined_cp1252_byte_and_oversized_fields_safely():
    cfg = SimpleNamespace(
        methods=SimpleNamespace(max_codebook_bytes=1_000_000, max_codes=20, note_chars=2000)
    )
    restored, report = codebook_from_csv(b"name,definition,include,exclude,example\n\x81,x,,,\n", cfg)
    assert not report["error"] and restored[0]["name"] == "\ufffd"
    malformed = b"name,definition,include,exclude,example\n" + b"x" * 150_000 + b",,,,\n"
    assert codebook_from_csv(malformed, cfg)[1]["error"] == "parse"


def test_linter_detects_auxiliary_openers_but_only_exempts_anything_else_closing():
    assert "closed" in {x.kind for x in lint_question("Is the process clear?")}
    assert "closed" in {x.kind for x in lint_question("Has your understanding changed?")}
    assert not lint_question("Is there anything else you would like to add?", "closing")
    assert "closed" in {x.kind for x in lint_question("Is everything complete?", "closing")}


def test_markdown_escape_protects_student_supplied_markup():
    escaped = markdown_escape("![remote](https://example.invalid) <img src=x>")
    assert "![remote]" not in escaped and "\\<img" in escaped
