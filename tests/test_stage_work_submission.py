from mentor.models import Project
from mentor.stages_work.checklist import auto_done
from mentor.stages_work.model import valid_http_url
from mentor.stages_work.revision import revision_log_markdown
from mentor.stages_work.submission import (
    check_abstract,
    check_title,
    count_venues,
    cover_letter_markdown,
    cover_letter_text,
    credit_statement,
    keyword_candidates,
    response_table_markdown,
    submission_markdown,
)


def test_count_venues_dedupes_and_sorts_preprints_last():
    papers = [
        {"title": "A study", "doi": "10/a", "venue": "The Journal X", "issns": ["123"]},
        {"title": "Duplicate", "doi": "10/a", "venue": "Journal X", "issns": ["456"]},
        {"title": "Preprint", "doi": "10/b", "venue": "arXiv"},
    ]
    found = count_venues(papers)
    assert found[0]["name"] == "The Journal X"
    assert found[-1]["preprint"] is True
    assert found[0]["issns"] == ["123", "456"]
    assert "10/a" not in found[0]["sjr"]


def test_abstract_title_keywords_and_cover_letter():
    assert check_abstract("", 10) == {"words": 0, "issues": []}
    assert check_abstract(
        "Background\nMethods\nResults\nConclusions",
        30,
        structured=True,
    )["issues"] == []
    assert check_title("A Short Title.") == [{"id": "full_stop"}]
    candidates = keyword_candidates("effect of treatment. treatment in adults.")
    assert "treatment treatment" not in {item["text"] for item in candidates}
    assert keyword_candidates("research methods research methods", "research")
    assert keyword_candidates("alpha beta alpha beta", "alpha", n=3) == [
        {"text": "alpha", "count": 2, "repeats_title": True},
        {"text": "alpha beta", "count": 2, "repeats_title": False},
        {"text": "beta", "count": 2, "repeats_title": False},
    ]
    assert "[editor name]" in cover_letter_text({})
    assert "<script>" not in cover_letter_markdown({"editor_name": "<script>"})


def test_structured_abstract_labels_can_appear_inline():
    result = check_abstract(
        "Background: context. Methods: survey. Results: findings. Conclusions: implications.",
        100,
        structured=True,
    )
    assert result["issues"] == []


def test_overlong_title_callback_leaves_saved_fields_unchanged(monkeypatch):
    from mentor.ui.stage_work import submission as ui_submission

    project = Project.new("title")
    project.stage_work["submission"] = {"title": "saved", "cover": {"manuscript_title": "saved cover"}}
    monkeypatch.setattr(ui_submission.st, "session_state", {"title_widget": "x" * 1000})
    ui_submission._save_title(project, "title_widget", 300)
    assert project.stage_work["submission"]["title"] == "saved"
    assert project.stage_work["submission"]["cover"]["manuscript_title"] == "saved cover"


def test_title_deduplication_ignores_terminal_punctuation_without_doi():
    assert count_venues([
        {"title": "A study.", "venue": "Journal A"},
        {"title": "A study", "venue": "Journal A"},
    ])[0]["count"] == 1


def test_credits_and_exports_escape_student_text():
    assert credit_statement([{"name": "Jane Doe", "roles": ["Methodology"]}]) == "Jane Doe: Methodology."
    assert "<script>" not in response_table_markdown([{"reviewer": "R1", "comment": "<script>x</script>"}])
    assert "<script>" not in submission_markdown({"title": "<script>x</script>"})
    hostile = "![image](https://example.org/pixel)"
    assert hostile not in cover_letter_markdown({"editor_name": hostile})
    assert hostile not in revision_log_markdown([{"section": hostile, "change": hostile}])
    assert hostile not in submission_markdown({"submission": {"title": hostile}})


def test_http_url_validator_rejects_malformed_host_and_accepts_valid_http():
    assert valid_http_url("https://example.org/path")
    assert not valid_http_url("https://[bad")
    assert not valid_http_url("javascript:alert(1)")


def test_auto_rules_for_all_nine_stage_6h_items():
    import json
    from pathlib import Path

    root = Path(__file__).parents[1] / "data/stages"
    project = Project.new("auto rules")
    sections = [
        {"id": "s", "heading": "Introduction", "target_words": 100, "type_section_id": "introduction"}
    ]
    project.stage_work = {
        "outline": {"paper_type": "empirical_imrad", "sections": sections},
        "drafting": {"tracker": {"s": {"current_words": 25}}, "moves": {"s": []}, "log": [{"id": "l"}]},
        "revision": {
            "diagnostics": {"words": 1},
            "citation_check": {"style": "numeric"},
            "log": [{"id": "r"}],
        },
        "submission": {"journal": {}, "abstract": "", "declarations": []},
    }
    assert auto_done("sections_drafted", project)
    assert auto_done("writing_logged", project)
    assert auto_done("diagnostics_run", project)
    assert auto_done("citations_checked", project)
    assert auto_done("revision_logged", project)

    from mentor.stages_work.content import load_paper_types

    intro = next(s for s in load_paper_types()[0]["sections"] if s["id"] == "introduction")
    project.stage_work["drafting"]["moves"]["s"] = list(range(len(intro["moves"])))
    assert auto_done("moves_checked", project)
    project.stage_work["drafting"]["moves"]["s"].pop()
    assert not auto_done("moves_checked", project)

    fit = json.loads((root / "journal_fit.json").read_text())
    declarations = json.loads((root / "declarations.json").read_text())
    submission = project.stage_work["submission"]
    submission["journal"] = {"name": "Example", "checks": {row["id"]: True for row in fit}}
    submission["abstract"] = (
        "Background: Purpose.\nMethods: Survey.\nResults: Found.\nConclusions: Useful."
    )
    submission["structured"] = True
    submission["declarations"] = [{"id": row["id"], "status": "done"} for row in declarations]
    assert auto_done("journal_fit_done", project)
    assert auto_done("abstract_checked", project)
    assert auto_done("declarations_done", project)


def test_submission_export_includes_untouched_fit_checks_and_declarations():
    exported = submission_markdown({"submission": {}})
    assert "scope" in exported
    assert "ethics" in exported


def test_submission_project_round_trip_keeps_good_fields_and_drops_malformed_url():
    project = Project.new("loader")
    project.stage_work["submission"] = {
        "journal": {"name": "Example", "url": "https://[bad", "word_limit": 0},
        "title": "Good title",
        "abstract": "Good abstract",
        "structured": True,
    }
    loaded = Project.from_dict(project.to_dict()).stage_work["submission"]
    assert loaded["journal"]["name"] == "Example"
    assert "url" not in loaded["journal"]
    assert loaded["title"] == "Good title"
    assert loaded["abstract"] == "Good abstract"
    assert loaded["structured"] is True


def test_loader_filters_unknown_declarations_before_caps_and_unknown_fit_checks():
    import json
    from pathlib import Path

    from mentor.models import STAGES_HARD_LIMITS
    from mentor.stages_work.model import clean_stage_work

    declarations = json.loads((Path(__file__).parents[1] / "data/stages/declarations.json").read_text())
    valid = declarations[0]["id"]
    raw = {
        "submission": {
            "declarations": [{"id": f"unknown-{index}", "status": "done"} for index in range(20)]
            + [{"id": valid, "status": "done"}],
            "journal": {"checks": {"unknown-check": True, "scope": True}},
        }
    }
    cleaned = clean_stage_work(raw, STAGES_HARD_LIMITS)
    submission = cleaned["submission"]
    assert submission["declarations"] == [{"id": valid, "status": "done", "note": ""}]
    assert submission["journal"]["checks"] == {"scope": True}
