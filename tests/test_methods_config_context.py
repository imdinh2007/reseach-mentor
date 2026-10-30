from dataclasses import replace

import pytest

from mentor.config import ConfigError, load_config
from mentor.llm.context import build_messages
from mentor.models import MethodsPlan, Project


def test_methods_config_defaults_and_validation(tmp_path):
    cfg = load_config()
    assert cfg.methods.max_rows == 50_000
    assert cfg.methods.review_max_tokens == 600
    for setting in ("alpha=0", "alpha=0.5", "max_rows=0", "unknown=1"):
        (tmp_path / "config.toml").write_text(f"[methods]\n{setting}\n", encoding="utf-8")
        with pytest.raises(ConfigError):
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
