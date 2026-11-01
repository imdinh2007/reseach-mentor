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


def test_v1_projects_get_fresh_ids_and_transcript_opt_in_is_checked() -> None:
    legacy = Project.new("Legacy").to_dict()
    legacy["schema_version"] = 1
    legacy.pop("id")
    first = Project.from_dict(legacy)
    second = Project.from_dict(legacy)
    assert len(first.id) == 32 and first.id != second.id
    assert first.to_dict()["schema_version"] == 2
    bad = Project.new("Bad").to_dict()
    bad["id"] = "A" * 32
    with pytest.raises(ValueError, match="id"):
        Project.from_dict(bad)
    bad = Project.new("Bad").to_dict()
    bad["save_transcripts"] = "yes"
    with pytest.raises(ValueError, match="save_transcripts"):
        Project.from_dict(bad)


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
        (lambda d: d.update(schema_version=3), "schema_version"),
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


def test_malformed_agreement_numbers_are_dropped_and_old_trust_keys_are_migrated():
    raw = Project.new("Agreement data").to_dict()
    raw["methods"] = {
        "agreement": {"n": 10**400, "kappa": "nan", "percent": 0.75, "junk": 9},
        "trust": {"dependability_audit_trail": True},
    }
    methods = Project.from_dict(raw).methods
    assert methods.agreement == {"percent": 0.75}
    assert methods.trust == {"audit_trail": True}


def test_methods_plan_round_trips_qualitative_and_mixed_fields_tolerantly():
    project = Project.new("Qualitative")
    project.methods.qual_approach_id = "ipa"
    project.methods.interview_guide = {
        "kind": "focus_group",
        "purpose": "experiences",
        "items": [{"section": "main", "text": "What happened?"}],
    }
    project.methods.transcripts = [
        {
            "id": "tr1",
            "name": "Interview",
            "text": "A paragraph.",
            "segment_mode": "paragraph",
            "checked": True,
        }
    ]
    project.methods.codebook = [
        {
            "id": "c1",
            "name": "Experience",
            "definition": "Definition",
            "include": "",
            "exclude": "",
            "example": "",
        }
    ]
    project.methods.codings = [{"transcript_id": "tr1", "segment": 0, "code_ids": ["c1"]}]
    project.methods.memos = [
        {"id": "m1", "ts": "2026-10-31", "text": "Memo", "code_id": "c1", "transcript_id": "tr1"}
    ]
    project.methods.themes = [{"id": "h1", "name": "Theme", "definition": "Meaning", "code_ids": ["c1"]}]
    project.methods.journal = [{"date": "2026-10-31", "text": "Reflective note"}]
    project.methods.trust = {"credibility": True}
    project.methods.agreement = {"n": 3, "percent": 0.8, "kappa": 0.5}
    project.methods.mixed_design_id = "convergent"
    project.methods.joint_display = [
        {"topic": "Topic", "quant": "Result", "qual": "Finding", "inference": "Together"}
    ]
    project.methods.planner_ticks = {"manual": True}
    restored = Project.from_dict(project.to_dict())
    assert restored.methods == project.methods
    raw = project.to_dict()
    raw["methods"]["codings"][0]["code_ids"].append("unknown")
    raw["methods"]["transcripts"].append({"id": 1, "text": 1})
    loaded = Project.from_dict(raw).methods
    assert loaded.codings[0]["code_ids"] == ["c1"]
    assert len(loaded.transcripts) == 1


def test_methods_nested_validation_deduplicates_names_ids_and_codings_and_drops_bad_types():
    raw = Project.new("Validation").to_dict()
    methods = raw["methods"]
    methods.update(
        interview_guide={"kind": [], "purpose": [], "items": [{"section": [], "text": "bad"}]},
        transcripts=[
            {"id": "same", "name": "Interview", "text": "One\n\nTwo", "segment_mode": [], "checked": True},
            {"id": "same", "name": "Interview", "text": "Other", "segment_mode": "paragraph"},
            {"id": "next", "name": "interview", "text": "Other", "segment_mode": "paragraph"},
        ],
        codebook=[
            {"id": "c", "name": "Code"},
            {"id": "c", "name": "Duplicate id"},
            {"id": "d", "name": "code"},
        ],
        codings=[
            {"transcript_id": "same", "segment": 0, "code_ids": ["c"]},
            {"transcript_id": "same", "segment": 0, "code_ids": ["d"]},
            {"transcript_id": "same", "segment": 12, "code_ids": ["c"]},
            {"transcript_id": [], "segment": 0, "code_ids": [[]]},
        ],
        memos=[{"id": "m", "ts": "", "text": "", "code_id": [], "transcript_id": []}],
    )
    loaded = Project.from_dict(raw).methods
    assert len(loaded.transcripts) == 2
    assert loaded.transcripts[0]["segment_mode"] == "paragraph"
    assert [x["name"] for x in loaded.transcripts] == ["Interview", "interview (2)"]
    assert [x["name"] for x in loaded.codebook] == ["Code", "code (2)"]
    assert loaded.codings == [{"transcript_id": "same", "segment": 0, "code_ids": ["c", "d"]}]
    assert loaded.memos[0]["code_id"] == loaded.memos[0]["transcript_id"] == ""


def test_methods_loader_segments_once_per_transcript_and_canonicalizes_long_references(monkeypatch):
    import mentor.methods.qual as qual

    calls = []
    original = qual.segment

    def counted(text, mode):
        calls.append(text)
        return original(text, mode)

    monkeypatch.setattr(qual, "segment", counted)
    tid = "transcript-id-that-is-longer-than-32-characters"
    cid = "code-id-that-is-longer-than-32-characters"
    raw = Project.new("Canonical").to_dict()
    raw["methods"].update(
        transcripts=[{"id": tid, "name": "T", "text": "one\n\ntwo", "segment_mode": "paragraph"}],
        codebook=[{"id": cid, "name": "C"}],
        codings=[{"transcript_id": tid, "segment": 1, "code_ids": [cid]} for _ in range(100)],
        themes=[{"id": "theme", "name": "H", "definition": "", "code_ids": [cid]}],
        memos=[{"id": "memo", "ts": "", "text": "", "code_id": cid, "transcript_id": tid}],
    )
    loaded = Project.from_dict(raw).methods
    assert len(calls) <= 1
    assert loaded.codings == [{"transcript_id": tid[:32], "segment": 1, "code_ids": [cid[:32]]}]
    assert loaded.themes[0]["code_ids"] == [cid[:32]]
    assert loaded.memos[0]["transcript_id"] == tid[:32]
    assert loaded.memos[0]["code_id"] == cid[:32]
