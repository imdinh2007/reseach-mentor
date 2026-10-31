from datetime import date

import pytest

from mentor.config import load_config
from mentor.models import Project
from mentor.stages_work.content import section_moves
from mentor.stages_work.context import stage_work_line
from mentor.stages_work.drafting import (
    count_words,
    section_progress,
    section_word_counts,
    split_body_references,
    writing_streak,
)


@pytest.mark.parametrize(
    "text, expected",
    [("well-designed O'Neil state-of-the-art", 3), ("2024 3.5", 3), ("Nghiên cứu và phát triển", 5)],
)
def test_count_words(text, expected):
    assert count_words(text) == expected


def test_count_callback_syncs_default_status_but_preserves_student_status(monkeypatch):
    from mentor.ui.stage_work import drafting as ui_drafting

    project = Project.new("status")
    project.stage_work["drafting"] = {"tracker": {}}
    state = {"count": 12}
    monkeypatch.setattr(ui_drafting.st, "session_state", state)
    ui_drafting._save_count(project, "section", "manual", "count")
    assert project.stage_work["drafting"]["tracker"]["section"]["status"] == "drafting"
    assert state["sw6-status-section"] == "drafting"

    project.stage_work["drafting"]["tracker"]["section"]["status"] = "revised"
    state["count"] = 25
    ui_drafting._save_count(project, "section", "manual", "count")
    assert state["sw6-status-section"] == "revised"


def test_status_callback_initializes_complete_tracker_row_for_reload(monkeypatch):
    from mentor.ui.stage_work import drafting as ui_drafting

    project = Project.new("status")
    project.stage_work["outline"] = {"sections": [{"id": "section", "heading": "Section"}]}
    state = {"status": "revised"}
    monkeypatch.setattr(ui_drafting.st, "session_state", state)
    ui_drafting._status(project, "section", "status")
    restored = Project.from_dict(project.to_dict())
    assert restored.stage_work["drafting"]["tracker"]["section"]["current_words"] == 0
    assert restored.stage_work["drafting"]["tracker"]["section"]["status"] == "revised"


def test_oversized_prefills_leave_log_and_tracker_widgets_unchanged(monkeypatch):
    from mentor.ui.stage_work import drafting as ui_drafting

    project = Project.new("prefill boundary")
    project.stage_work["drafting"] = {"tracker": {"section": {"current_words": 100001}}, "log": []}
    state = {"words": 7, "draft-log-total": 6, "tracker-widget": 9}
    monkeypatch.setattr(ui_drafting.st, "session_state", state)

    ui_drafting._prefill_change(project, "words")
    assert state == {
        "words": 7,
        "draft-log-total": 6,
        "tracker-widget": 9,
        "draft-log-prefill-too-large": True,
    }
    assert project.stage_work["drafting"]["log"] == []

    ui_drafting._save_value(project, "section", "draft", 1000001, "tracker-widget")
    assert state["tracker-widget"] == 9
    assert state["drafting-count-too-large"] is True
    assert project.stage_work["drafting"]["tracker"]["section"] == {"current_words": 100001}


def test_changing_custom_function_clears_old_move_indexes_and_widget_state(monkeypatch):
    from mentor.ui.stage_work import drafting as ui_drafting

    project = Project.new("moves")
    project.stage_work["drafting"] = {
        "section_functions": {"custom": "methods"},
        "moves": {"custom": [0, 1, 2]},
    }
    state = {"function": "discussion", "sw6-move-custom-0": True, "unrelated": 1}
    monkeypatch.setattr(ui_drafting.st, "session_state", state)
    ui_drafting._choose_function(project, "custom", "function", {"discussion": "discussion"})
    assert project.stage_work["drafting"]["moves"] == {}
    assert "sw6-move-custom-0" not in state
    assert state["unrelated"] == 1


def test_section_count_handles_numbered_headings_and_references():
    text = """I. Introduction
A careful first section.
2.1 Methods:
We sampled 10 students.
B. Results.
Results are clear.
References
Ignored words here."""
    assert section_word_counts(text, ["Introduction", "Methods", "Results", "Missing"]) == {
        "Introduction": 4,
        "Methods": 4,
        "Results": 3,
        "Missing": None,
    }


def test_numbering_normalization_preserves_heading_words_and_uses_last_references_heading():
    text = "Did we measure A survey?\none\nReferences\nSmith 2020\nII. References:\nBrown 2021"
    body, refs = split_body_references(text)
    assert body == "Did we measure A survey?\none\nReferences\nSmith 2020"
    assert refs == "Brown 2021"
    assert section_word_counts("Did we measure\none", ["Did we measure"]) == {"Did we measure": 1}


def test_duplicate_heading_lines_count_each_occurrence_but_heading_map_keeps_last():
    text = "Background\none two\nBackground\nthree four"
    assert section_word_counts(text, {"one": "Background", "two": "Background"}) == {"one": 2, "two": 2}


@pytest.mark.parametrize(
    "days, today, expected",
    [(["2026-10-31"], "2026-10-31", 1), (["2026-10-30"], "2026-10-31", 1), (["2026-10-29"], "2026-10-31", 0)],
)
def test_writing_streak(days, today, expected):
    entries = [{"date": d, "words": 10} for d in reversed(days)]
    assert writing_streak(entries, date.fromisoformat(today)) == expected


def test_streak_ignores_zero_word_entries_and_counts_unique_days():
    entries = [
        {"date": "2026-10-30", "words": 0},
        {"date": "2026-10-30", "words": 4},
        {"date": "2026-10-30", "words": 2},
    ]
    assert writing_streak(entries, date(2026, 10, 31)) == 1


def test_section_progress_flags():
    sections = [{"id": "a", "heading": "A", "target_words": 100}]
    result = section_progress(sections, {"a": {"current_words": 130, "status": "drafted"}})
    assert result["percent"] == 130
    assert result["rows"][0]["over_budget"] is True


def test_move_resolver_uses_saved_paper_type_for_shared_section_ids():
    section = {"type_section_id": "methods"}
    empirical = section_moves(section, "empirical_imrad")
    systematic = section_moves(section, "systematic_review")
    assert empirical and systematic
    assert empirical != systematic


def test_stage_work_loader_keeps_valid_rows_drops_bad_fields_and_old_projects():
    project = Project.new("test")
    project.stage_work = {
        "outline": {"sections": [{"id": "s1", "heading": "Methods", "target_words": 50}]},
        "drafting": {
            "tracker": {
                "s1": {"current_words": 12, "source": ["bad"], "status": "drafting"},
                "old": {"current_words": 20},
            },
            "moves": {"s1": [0, 20, "bad", True]},
        },
    }
    restored = Project.from_dict(project.to_dict())
    assert restored.stage_work["drafting"]["tracker"]["s1"] == {"current_words": 12, "status": "drafting"}
    assert restored.stage_work["drafting"]["moves"]["s1"] == [0]
    old = Project.from_dict(
        {key: value for key, value in Project.new("old").to_dict().items() if key != "stage_work"}
    )
    assert old.stage_work == {}


def test_stage_work_loader_drops_impossible_calendar_dates_and_duplicate_log_ids():
    project = Project.new("test")
    project.stage_work = {
        "outline": {"sections": [{"id": "s", "heading": "Methods", "target_words": 20}]},
        "drafting": {
            "log": [
                {"id": "same", "date": "2026-02-30", "words": 1},
                {"id": "same", "date": "2026-02-28", "words": 2},
                {"id": "same", "date": "2026-03-01", "words": 3},
            ]
        },
        "revision": {"log": [{"id": "r", "change": "partially valid"}]},
    }
    loaded = Project.from_dict(project.to_dict()).stage_work
    assert [row["date"] for row in loaded["drafting"]["log"]] == ["2026-02-28", "2026-03-01"]
    assert loaded["drafting"]["log"][0]["id"] != loaded["drafting"]["log"][1]["id"]
    assert loaded["revision"]["log"][0].get("section", "") == ""


def test_stage_work_context_never_contains_drafting_revision_or_submission_text():
    project = Project.new("test")
    project.stage_work = {
        "drafting": {"tracker": {"s1": {"pasted": "SECTION_SECRET"}}},
        "revision": {"log": [{"change": "REVIEW_SECRET"}]},
        "submission": {
            "abstract": "ABSTRACT_SECRET",
            "title": "TITLE_SECRET",
            "cover": {"why_journal": "COVER_SECRET"},
        },
    }
    line = stage_work_line(project, load_config())
    assert all(
        secret not in line
        for secret in ("SECTION_SECRET", "REVIEW_SECRET", "ABSTRACT_SECRET", "TITLE_SECRET", "COVER_SECRET")
    )
