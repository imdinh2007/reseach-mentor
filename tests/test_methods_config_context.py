from dataclasses import replace

import pytest

from mentor.config import ConfigError, load_config
from mentor.llm.context import build_messages
from mentor.models import MethodsPlan, Project


def test_methods_config_defaults_and_validation(tmp_path):
    cfg = load_config()
    assert cfg.methods.max_rows == 50_000
    assert cfg.methods.review_max_tokens == 600
    assert cfg.methods.max_transcripts == 30
    assert cfg.methods.max_coding_rows == 20_000
    for setting in ("alpha=0", "alpha=0.5", "max_rows=0", "max_codes=0", "unknown=1"):
        (tmp_path / "config.toml").write_text(f"[methods]\n{setting}\n", encoding="utf-8")
        with pytest.raises(ConfigError):
            load_config(tmp_path / "config.toml")
    (tmp_path / "config.toml").write_text("[methods]\nmax_transcript_chars=300000\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="must be at most 200000"):
        load_config(tmp_path / "config.toml")


def test_methods_plan_round_trip_old_project_and_tolerant_bad_data():
    project = Project.new("Lab plan")
    project.methods = MethodsPlan(
        approach="quantitative",
        chooser_answers={"aim": "compare"},
        design_id="cross_sectional",
        test_id="independent_t",
        power=[{"n_total": 128}],
    )
    saved = project.to_dict()
    restored = Project.from_dict(saved)
    assert restored.methods.test_id == "independent_t"
    del saved["methods"]
    assert Project.from_dict(saved).methods == MethodsPlan()
    saved["methods"] = "not a plan"
    assert Project.from_dict(saved).methods == MethodsPlan()


def test_methods_context_is_capped_and_does_not_include_dataset_data():
    cfg = load_config()
    cfg = replace(cfg, methods=replace(cfg.methods, context_chars=30))
    project = Project.new("Paper")
    project.methods.approach = "quantitative"
    project.methods.design_id = "cross_sectional"
    project.methods.test_id = "independent_t"
    project.methods.power = [{"n_total": 42}]
    project.methods.survey = {"items": [{"text": "secret question"}]}
    messages = build_messages(system_prompt="Prompt", project=project, cfg=cfg)
    system = messages[0]["content"]
    section = system.split("## Methods Lab plan\n", 1)[1].split("\n##", 1)[0]
    assert len(section) == 30
    assert "secret question" not in system
    assert "planned sample" not in section


def test_methods_context_uses_complete_survey_responses_and_is_absent_when_empty():
    cfg = load_config()
    project = Project.new("Survey sample")
    empty_system = build_messages(system_prompt="Prompt", project=project, cfg=cfg)[0]["content"]
    assert "## Methods Lab plan" not in empty_system
    project.methods.power = [
        {"kind": "survey_proportion", "n_complete": 278, "n_total": 278, "invitations": 927}
    ]
    system = build_messages(system_prompt="Prompt", project=project, cfg=cfg)[0]["content"]
    section = system.split("## Methods Lab plan\n", 1)[1].split("\n##", 1)[0]
    assert "planned sample: 278" in section
    assert "927" not in section


def test_methods_context_includes_only_capped_approach_titles_not_private_qual_data():
    cfg = load_config()
    project = Project.new("Private methods project")
    project.methods.qual_approach_id = "reflexive_ta"
    project.methods.mixed_design_id = "explanatory_sequential"
    project.methods.transcripts = [
        {"id": "t", "name": "Transcript LEAK_NAME_6D", "text": "TRANSCRIPT_SECRET_6D", "checked": True}
    ]
    project.methods.codings = [{"transcript_id": "t", "segment": 0, "code_ids": ["c"]}]
    project.methods.codebook = [{"id": "c", "name": "CODEBOOK_SECRET_6D"}]
    project.methods.memos = [{"id": "m", "text": "MEMO_SECRET_6D"}]
    project.methods.themes = [{"id": "h", "name": "THEME_SECRET_6D"}]
    project.methods.journal = [{"date": "2026-10-31", "text": "JOURNAL_SECRET_6D"}]
    project.methods.joint_display = [{"topic": "JOINT_SECRET_6D"}]
    messages = build_messages(system_prompt="Prompt", project=project, cfg=cfg)
    rendered = "\n".join(message["content"] for message in messages)
    assert "qualitative approach: reflexive thematic analysis" in rendered
    assert "mixed design: explanatory sequential" in rendered
    for marker in (
        "TRANSCRIPT_SECRET_6D",
        "LEAK_NAME_6D",
        "CODEBOOK_SECRET_6D",
        "MEMO_SECRET_6D",
        "THEME_SECRET_6D",
        "JOURNAL_SECRET_6D",
        "JOINT_SECRET_6D",
    ):
        assert marker not in rendered
