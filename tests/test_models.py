from datetime import date

import pytest

from mentor.models import LEVELS, Message, Project, ProjectDetails, ReferenceTemplate, stage_progress_counts


def test_project_round_trip_and_fills_missing_stage_progress() -> None:
    project = Project.new("A paper")
    project.details = ProjectDetails("Biology", "Plant growth", "phd", deadline=date(2027, 2, 1))
    project.messages.append(Message("user", "Help me plan", "topic_gap"))
    project.references.append(ReferenceTemplate("Paper", "https://example.org", "CC BY", "OpenAlex", "IMRaD"))
    project.spelling_dictionary = ["covid", "workflow"]
    restored = Project.from_dict(project.to_dict())
    assert restored.to_dict() == project.to_dict()
    assert restored.details.deadline == date(2027, 2, 1)
    minimal = project.to_dict()
    minimal["stage_progress"] = {"topic_gap": 25}
    assert Project.from_dict(minimal).stage_progress["methodology"] == 0


def test_legacy_reference_template_without_optional_fields_loads() -> None:
    data = Project.new("Legacy paper").to_dict()
    data["references"] = [
        {
            "title": "Synthetic template",
            "url": "https://example.test/article",
            "license": "CC BY",
            "source": "DOAJ",
            "structure_summary": "Sections: Introduction; Methods.",
        }
    ]
    reference = Project.from_dict(data).references[0]
    assert reference.doi == ""
    assert reference.year is None
    assert reference.venue == ""


def test_context_start_index_round_trip_and_legacy_default() -> None:
    project = Project.new("A paper")
    project.messages.append(Message("user", "Hi", "topic_gap"))
    project.context_start_index = 1
    assert Project.from_dict(project.to_dict()).context_start_index == 1
    legacy = project.to_dict()
    del legacy["context_start_index"]
    assert Project.from_dict(legacy).context_start_index == 0


def test_progress_uses_rounded_mean() -> None:
    project = Project.new("Paper")
    project.stage_progress.update({"topic_gap": 100, "research_questions": 50})
    assert project.overall_progress() == 19


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.update(schema_version=2), "schema_version"),
        (lambda d: d.update(schema_version=True), "schema_version"),
        (lambda d: d.update(schema_version=1.0), "schema_version"),
        (
            lambda d: d["messages"].append(
                {
                    "role": "system",
                    "content": "x",
                    "stage_id": "topic_gap",
                    "created_at": "2025-01-01T00:00:00+00:00",
                }
            ),
            "role",
        ),
        (lambda d: d["stage_progress"].update(topic_gap=101), "0 to 100"),
        (lambda d: d["details"].update(level="expert"), "academic level"),
        (lambda d: d.update(current_stage_id="missing"), "stage id"),
        (lambda d: d.update(context_start_index=True), "context_start_index"),
        (lambda d: d.update(context_start_index=-1), "context_start_index"),
        (lambda d: d.update(context_start_index=1), "context_start_index"),
    ],
)
def test_validation_rejects_bad_data(mutate, message: str) -> None:
    data = Project.new("Paper").to_dict()
    mutate(data)
    with pytest.raises(ValueError, match=message):
        Project.from_dict(data)


def test_reference_limit_and_level_constants() -> None:
    data = Project.new("Paper").to_dict()
    data["references"] = [
        {"title": str(i), "url": "url", "license": "license", "source": "source", "structure_summary": ""}
        for i in range(4)
    ]
    with pytest.raises(ValueError, match="at most 3"):
        Project.from_dict(data)
    assert set(LEVELS) == {"undergraduate", "masters", "phd"}


def test_spelling_dictionary_legacy_default_and_validation() -> None:
    legacy = Project.new("Paper").to_dict()
    legacy.pop("spelling_dictionary")
    assert Project.from_dict(legacy).spelling_dictionary == []
    invalid = Project.new("Paper").to_dict()
    invalid["spelling_dictionary"] = ["bad word"]
    with pytest.raises(ValueError, match="spelling_dictionary"):
        Project.from_dict(invalid)


@pytest.mark.parametrize("value", ["word", ["bad word"], ["x" * 41], ["word", 3], ["bad_"]])
def test_spelling_dictionary_rejects_invalid_types_and_lengths(value) -> None:
    data = Project.new("Paper").to_dict()
    data["spelling_dictionary"] = value
    with pytest.raises(ValueError, match="spelling_dictionary"):
        Project.from_dict(data)


def test_spelling_dictionary_accepts_500_words_and_rejects_501() -> None:
    data = Project.new("Paper").to_dict()
    data["spelling_dictionary"] = ["w" + chr(97 + index // 26) + chr(97 + index % 26) for index in range(500)]
    assert len(Project.from_dict(data).spelling_dictionary) == 500
    data["spelling_dictionary"].append("extra")
    with pytest.raises(ValueError, match="spelling_dictionary"):
        Project.from_dict(data)


def test_stage_progress_counts_include_empty_current_stage_as_active() -> None:
    counts = stage_progress_counts({"topic_gap": 100, "research_questions": 40}, "methodology")
    assert counts == {"done": 1, "in_progress": 2, "not_started": 5}


def test_methods_plan_round_trips_and_drops_malformed_nested_fields():
    project = Project.new("Plan paper")
    project.methods.approach = "quantitative"
    project.methods.test_id = "independent_t"
    project.methods.power = [{"kind": "survey_proportion", "n_total": 278, "n_complete": 278}]
    project.methods.survey = {
        "scale_id": "agreement",
        "points": 5,
        "na": True,
        "items": [{"text": "A valid item", "reverse": False}],
    }
    restored = Project.from_dict(project.to_dict())
    assert restored.methods == project.methods
    malformed = project.to_dict()
    malformed["methods"] = {
        "approach": [],
        "test_id": "unknown",
        "power": [{"kind": "survey_proportion", "n_total": "278"}],
        "results": [{"test_id": "independent_t", "p": {"bad": True}}],
        "survey": {"scale_id": "agreement", "points": "5", "na": "yes", "items": "not-a-list"},
    }
    plan = Project.from_dict(malformed).methods
    assert plan.approach == "" and plan.test_id == ""
    assert not plan.power and not plan.results
    assert plan.survey["points"] == 5 and plan.survey["na"] is True and plan.survey["items"] == []
    old = Project.new("Old schema").to_dict()
    old.pop("methods")
    assert Project.from_dict(old).methods.approach == ""


def test_infinite_effect_uses_explicit_serializable_marker():
    project = Project.new("Infinite odds paper")
    project.methods.results = [
        {
            "test_id": "fisher_exact",
            "n": 4,
            "statistic": 0.0,
            "df": "",
            "p": 0.2,
            "effect": None,
            "effect_note": "infinite",
        }
    ]
    restored = Project.from_dict(project.to_dict())
    assert restored.methods.results[0]["effect"] is None
    assert restored.methods.results[0]["effect_note"] == "infinite"
