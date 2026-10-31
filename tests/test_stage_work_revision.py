import pytest

from mentor.stages_work.citations import _author_cites, check_citations
from mentor.stages_work.diagnostics import diagnose
from mentor.stages_work.revision import response_table_markdown


def test_diagnostics_hand_count_and_passive_heuristic():
    result = diagnose("We studied data. It is widely used. They were interviewed.", long_sentence_words=3)
    assert result["words"] == 10
    assert result["sentences"] == 3
    assert result["avg_sentence_length"] == 3.3
    assert result["passive_share"] == pytest.approx(2 / 3, abs=0.001)


def test_needed_and_indeed_are_not_passives():
    assert diagnose("It is needed. It was indeed useful.")["passive_share"] == 0


def test_three_sentence_window_hedges_boosters_weak_words_and_first_person():
    result = diagnose(
        "We show a result. This result may indicate value. This result clearly supports it.",
        weak_phrases=[{"label": "show", "word": "show"}],
    )
    assert result["first_person"] == 1
    assert result["hedges"]["count"] == 1
    assert result["boosters"]["count"] == 1
    assert result["repeated_words"] == [{"word": "result", "sentence": 1}]
    assert result["weak_words"] == ["show"]


def test_figure_and_table_order_gaps_and_backwards_citations():
    result = diagnose("Figure 3 comes first. Figure 2 follows. Table 1 is here.")
    assert result["figure_table_issues"] == ["Figure 3 is cited but Figure 1 never is"]


def test_vietnamese_diagnostics_counts_are_sane():
    result = diagnose("Nghiên cứu này có kết quả. Chúng tôi phân tích dữ liệu.")
    assert result["words"] == 12
    assert result["sentences"] == 2


def test_abbreviations_defined_both_directions():
    defined = diagnose("Body mass index (BMI) was recorded. BMI (body mass index) matters.")
    assert "BMI" not in defined["undefined_abbreviations"]
    used_early = diagnose("BMI was recorded. Body mass index (BMI) matters.")
    assert "BMI" in used_early["undefined_abbreviations"]


def test_abbreviation_boundaries_plural_and_plausible_definitions():
    result = diagnose("COVID-19 affected BMIs. Bare (BMI) and BMI (n = 100) were reported.")
    assert result["undefined_abbreviations"] == ["BMI"]


def test_abbreviation_definition_checks_initials_and_rejects_parenthetical_notes():
    defined = diagnose("Body mass index (BMI) was recorded. BMIs increased.")
    assert "BMI" not in defined["undefined_abbreviations"]
    assert diagnose("BMI (see Appendix) was recorded.")["undefined_abbreviations"] == ["BMI"]
    assert diagnose("BMI (n = 100) was reported.")["undefined_abbreviations"] == ["BMI"]


def test_table_explicit_list_does_not_fill_missing_number_but_range_does():
    listed = diagnose("Tables 1 and 3 are shown.")
    assert listed["figure_table_issues"] == ["Table 3 is cited but Table 2 never is"]
    ranged = diagnose("Tables 1–3 are shown.")
    assert ranged["figure_table_issues"] == []
    assert diagnose("Figs. 1–4 are shown.")["figure_table_issues"] == []


def test_citation_numeric_missing_unused_and_order():
    result = check_citations("Text [2, 4-5].\nReferences\n[2] One\n[3] Two\n[6] Six", "numeric")
    assert result["cited_not_listed"] == [4, 5]
    assert result["listed_not_cited"] == [3, 6]
    assert result["order_ok"] is True
    assert result["gaps"] == [1, 3]


def test_citation_heading_vi_and_author_year_year_mismatch():
    result = check_citations(
        "Claim (Smith, 2020).\nTài liệu tham khảo\nSmith, J. (2019). Work.", "author-year"
    )
    assert result["year_mismatches"] == [("smith", "2020")]
    assert result["listed_not_cited"] == []


def test_citation_org_boundary_narrative_and_page_numbers_do_not_become_years():
    result = check_citations(
        "World Health Organization (2020) reported this. (Smith, 2020, pp. 1234-1240).\n"
        "References\nWorld Health Organization. 2020. Report.\nSmith, J. (2020). Study.",
        "author-year",
    )
    assert result["cited_not_listed"] == []
    assert result["listed_not_cited"] == []
    assert result["year_mismatches"] == []
    assert _author_cites("(N = 1500)") == set()


def test_citation_page_locator_years_are_removed_before_extraction():
    assert _author_cites("(Smith, 2020, pp. 1999–2001)") == {("smith", "2020")}


def test_two_word_narrative_organisation_matches_its_reference_key():
    result = check_citations(
        "European Commission (2020) reported this.\nReferences\nEuropean Commission. (2020). Report.",
        "author-year",
    )
    assert result["cited_not_listed"] == []
    assert result["listed_not_cited"] == []


def test_narrative_coauthors_are_parsed_once_and_sentence_opener_is_not_a_label():
    result = check_citations(
        "Smith and Jones (2020) report this. As European Commission (2020) agrees.\n"
        "References\nSmith, J. (2020). Work.\nJones, J. (2020). Other work.\n"
        "European Commission. (2020). Report.",
        "author-year",
    )
    assert result["cited_not_listed"] == []
    assert result["listed_not_cited"] == [("jones", "2020")]
    assert "aseuropeancommission|2020" not in result["display_labels"]
    assert _author_cites("Smith & Jones (2020); Smith et al. (2020)") == {("smith", "2020")}


def test_numeric_gap_preview_is_bounded_and_large_numbers_are_unusual():
    for text in ("[999999999999999999999]", "[5, 999999]", "[10000]"):
        result = check_citations(text, "numeric")
        assert len(result["gaps"]) <= 30
        assert result["gaps_more"] >= 0
    assert check_citations("[999999999999999999999]", "numeric")["unusual_numbers"] == []
    result = check_citations("[1, 1000]", "numeric")
    assert result["gaps"] == []
    assert result["unusual_numbers"] == [1000]


def test_oversized_numeric_reference_entries_are_ignored_safely():
    huge = "9" * 4301
    result = check_citations(f"[1]\nReferences\n[{huge}] Huge entry", "numeric")
    assert result["cited_not_listed"] == [1]
    assert result["listed"] == 0


def test_abbreviation_capitals_can_be_separated_by_digits_and_preview_trims_both_edges():
    result = diagnose(
        "A wordy sentence precedes this abbreviation and supplies the context. BMI is useful."
    )
    preview = result["undefined_abbreviation_details"][0]["preview"]
    assert preview.startswith("…")
    assert " BMI is useful." in preview
    trailing = diagnose(
        "BMI is useful. " + "A long trailing context follows this note. " * 8
    )["undefined_abbreviation_details"][0]["preview"]
    assert trailing.endswith("…")
    assert diagnose("B2B models were assessed.")["undefined_abbreviations"] == ["B2B"]


def test_abbreviation_preview_keeps_every_edge_word_complete():
    import re

    text = "BMI is useful. This sentence contains explanatory details about the measured outcome."
    preview = diagnose(text)["undefined_abbreviation_details"][0]["preview"]
    source_words = set(re.findall(r"(?u)[^\W_]+(?:[-’'][^\W_]+)*", text))
    preview_words = re.findall(r"(?u)[^\W_]+(?:[-’'][^\W_]+)*", preview)
    assert preview.endswith("…")
    assert preview_words
    assert all(word in source_words for word in preview_words)


def test_oversized_figure_numbers_are_ignored_safely():
    result = diagnose(f"Figure {'7' * 4301} is mentioned.")
    assert result["figure_table_issues"] == []


def test_author_year_match_count_handles_et_al_and_ampersand_for_auto_ties():
    assert check_citations("(Smith et al., 2020) [1]", "auto")["style"] == "author-year"
    assert check_citations("(Smith & Jones, 2020) [1]", "auto")["style"] == "author-year"
    result = check_citations("(N = 1500) (Smith, 2020)", "author-year")
    assert all(not key.startswith("|") for key in result["display_labels"])


def test_response_export_falls_back_to_editor_for_invalid_reviewer_values():
    exported = response_table_markdown([{"reviewer": [], "comment": "A comment"}])
    assert "## Editor" in exported
    assert "A comment" in exported


def test_invalid_response_reviewer_loads_as_editor():
    from mentor.models import Project

    project = Project.new("reviewer")
    project.stage_work["revision"] = {
        "responses": [{"id": "r", "reviewer": [], "comment": "A comment", "status": "done"}]
    }
    loaded = Project.from_dict(project.to_dict()).stage_work["revision"]["responses"][0]
    assert loaded["reviewer"] == "Editor"
    assert loaded["comment"] == "A comment"


def test_citation_checker_uses_pasted_reference_list_when_heading_is_absent():
    result = check_citations("Claim (Smith, 2020).", "author-year", "Smith, J. (2020). Study.")
    assert result["cited_not_listed"] == []
    assert result["listed_not_cited"] == []


def test_numeric_gaps_are_separate_from_increasing_first_appearance_order():
    result = check_citations("[1] [2] [4]\nReferences\n[1] A\n[2] B\n[4] D", "numeric")
    assert result["order_ok"] is True
    assert result["gaps"] == [3]


def test_auto_style_tie_uses_citation_occurrence_count_before_deduplication():
    result = check_citations("(Smith, 2020) (Smith, 2020) [1] [2]\nReferences\n[1] A\n[2] B", "auto")
    assert result["style"] == "author-year"


def test_citations_multiple_years_particles_pages_and_numeric_reference_forms():
    body = """(Smith, 2019, 2020; van der Waals, 2021, p. 5; O'Neil, 2018;
        Smith & Jones, 2020a; Smith and Jones, 2020b; Smith et al., 2022;
        e.g., Smith, 2023; Smith, n.d.)"""
    refs = """References
        Smith, J. (2019). X
        Smith, J. (2020). X
        van der Waals, A. (2021). X
        O'Neil, R. (2018). X
        Smith, J. (2020a). X
        Smith, J. (2020b). X
        Smith, J. (2022). X
        Smith, J. (2023). X
        Smith, J. (n.d.). X"""
    result = check_citations(body + "\n" + refs, "author-year")
    assert _author_cites(body) == {
        ("smith", "2019"), ("smith", "2020"), ("vanderwaals", "2021"),
        ("oneil", "2018"), ("smith", "2020a"), ("smith", "2020b"),
        ("smith", "2022"), ("smith", "2023"), ("smith", "n.d."),
    }
    assert result["cited_not_listed"] == []
    numeric = check_citations(
        "[1, 3–5] [2-4]\nReferences\n[1] one\n2. two\n3) three\n4. four\n5. five", "numeric"
    )
    assert numeric["cited_not_listed"] == []
    assert numeric["listed_not_cited"] == []
    assert numeric["order_ok"] is False
