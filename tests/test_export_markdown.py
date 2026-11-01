from datetime import UTC, datetime

from mentor.export import project_to_markdown
from mentor.models import Message, Project, ReferenceTemplate


def test_project_markdown_groups_messages_and_escapes_headings():
    project = Project.new("A # paper\nwith unsafe name")
    project.messages = [
        Message("user", "Question", "topic_gap"),
        Message("assistant", "Answer", "topic_gap"),
        Message("notice", "Context refreshed", "outline"),
    ]
    now = datetime(2026, 11, 1, tzinfo=UTC)
    result = project_to_markdown(project, "en", now=now)
    assert "# A \\# paper with unsafe name" in result
    assert "1. Topic & research gap — 0%" in result
    assert "## Conversation\n\n### 1. Topic & research gap" in result
    assert "**You** ·" in result and "Question" in result and "**Mentor** ·" in result
    assert "_Context refreshed_" in result
    assert str(now.isoformat()) in result
    assert "API key" not in result and "DATABASE_URL" not in result


def test_export_labels_are_translated():
    project = Project.new("Paper")
    english = project_to_markdown(project, "en")
    vietnamese = project_to_markdown(project, "vi")
    assert "**Field:**" in english
    assert "**Lĩnh vực:**" in vietnamese
    assert "## Stage work" in english
    assert "## Nội dung giai đoạn" in vietnamese


def test_export_includes_saved_review_work_memory_and_language_specific_titles():
    project = Project.new("Paper")
    project.details.level = "phd"
    project.memory_summary = "Saved memory"
    project.memory_updated_at = "2026-10-31T00:00:00+00:00"
    project.stage_work = {
        "literature_review": {
            "inclusion": ["peer reviewed"],
            "exclusion": ["editorial"],
            "from_year": 2020,
            "to_year": 2025,
            "databases": ["google_scholar"],
        },
        "revision": {
            "diagnostics": {"words": 30},
            "citation_check": {"style": "numeric", "cited": 2},
            "reviewer_ticks": {"clarity": True},
        },
    }
    project = Project.from_dict(project.to_dict())
    english = project_to_markdown(project, "en")
    vietnamese = project_to_markdown(project, "vi")
    assert "Updated: 2026-10-31" in english
    assert "Literature criteria" in english and "Google Scholar" in english
    assert "peer reviewed" in english and "editorial" in english and "2020" in english and "2025" in english
    assert "Revision diagnostics" in english and "Citation check" in english
    assert "Reviewer checklist" in english
    assert "Nội dung giai đoạn" in vietnamese
    assert "Tiến sĩ" in vietnamese


def test_deferred_download_keeps_the_language_captured_before_execution():
    from mentor.ui.projects import _markdown_download

    project = Project.new("Paper")
    project.details.level = "phd"
    download = _markdown_download(project, "vi")
    assert "Tiến sĩ" in download() and "PhD" not in download()


def test_export_includes_real_reference_and_literature_matrix_rows():
    project = Project.new("Paper")
    project.references = []
    project.stage_work = {
        "literature_review": {
            "sources": [
                {
                    "id": "r1",
                    "title": "Saved matrix source",
                    "authors": "A Author",
                    "year": "2023",
                    "venue": "Journal",
                    "finding": "A useful finding",
                }
            ],
        }
    }
    restored = Project.from_dict(project.to_dict())
    restored.references = [
        ReferenceTemplate(
            "A study",
            "https://example.test/paper",
            "Open",
            "source",
            "Introduction and methods",
            "10.1234/example",
            2024,
            "Journal",
        )
    ]
    result = project_to_markdown(restored, "en")
    assert "A study" in result and "10\\.1234/example" in result and "Journal" in result
    assert "Saved matrix source" in result and "A useful finding" in result
