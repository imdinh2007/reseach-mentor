from dataclasses import replace

from mentor.config import load_config
from mentor.llm.context import build_messages
from mentor.models import Message, Project, ProjectDetails, ReferenceTemplate


def test_context_sections_omission_labels_reference_cut_and_current_stage() -> None:
    cfg = load_config()
    cfg = replace(cfg, context=replace(cfg.context, reference_summary_max_chars=4, recent_messages=2))
    project = Project.new("Paper")
    project.details = ProjectDetails(field="Biology", level="masters")
    project.current_stage_id = "methodology"
    project.references = [ReferenceTemplate("Title", "url", "CC", "OpenAlex", "abcdefgh")]
    project.messages = [Message("notice", "excluded", "topic_gap"), Message("user", "hello", "topic_gap")]

    messages = build_messages(system_prompt="Prompt", project=project, cfg=cfg)
    system = messages[0]["content"]
    assert "## Project details" in system
    assert "Level: Master's" in system
    assert "Deadline: not provided yet" in system
    assert "## Current stage: 4 of 8 — Methodology" in system
    assert "## Reference article structures" in system
    assert "structure: abc…" in system
    assert "excluded" not in system
    assert "Project memory" not in system
    assert messages[1:] == [{"role": "user", "content": "hello"}]


def test_context_reference_block_caps_three_summaries() -> None:
    cfg = load_config()
    cfg = replace(cfg, context=replace(cfg.context, reference_summary_max_chars=25))
    project = Project.new("Paper")
    project.references = [
        ReferenceTemplate(f"Template {index}", "https://example.test", "CC", "OpenAlex", "x" * 100)
        for index in range(3)
    ]
    system = build_messages(system_prompt="Prompt", project=project, cfg=cfg)[0]["content"]
    block = system.split("## Reference article structures\n", 1)[1].split("\n## ", 1)[0]
    summaries = [line.rsplit("structure: ", 1)[1] for line in block.splitlines() if "structure: " in line]
    assert len(summaries) == 3
    assert all(len(summary) <= 26 for summary in summaries)


def test_system_language_rule_reaches_build_messages_in_english() -> None:
    from mentor.config import load_system_prompt

    cfg = load_config()
    prompt = load_system_prompt(cfg)
    project = Project.new("Paper")
    messages = build_messages(system_prompt=prompt, project=project, cfg=cfg)
    assert "Reply in the language of the student's latest message." in messages[0]["content"]
    assert "Anything meant for the paper stays in English" in messages[0]["content"]
    assert "## Current stage: 1 of 8 — Topic & research gap" in messages[0]["content"]


def test_context_respects_start_index_and_recent_window() -> None:
    cfg = load_config()
    cfg = replace(cfg, context=replace(cfg.context, recent_messages=2))
    project = Project.new("Paper")
    project.messages = [
        Message("user", "old", "topic_gap"),
        Message("user", "one", "topic_gap"),
        Message("assistant", "two", "topic_gap"),
        Message("user", "three", "topic_gap"),
    ]
    project.context_start_index = 1
    messages = build_messages(system_prompt="Prompt", project=project, cfg=cfg)
    assert messages[1:] == [{"role": "user", "content": "three"}]
    assert "Student: one" in messages[0]["content"]
    assert "Mentor: two" in messages[0]["content"]
    assert "old" not in messages[0]["content"]


def test_context_shifts_assistant_first_window_into_bounded_digest() -> None:
    cfg = load_config()
    cfg = replace(cfg, context=replace(cfg.context, recent_messages=2))
    project = Project.new("Paper")
    project.messages = [
        Message("user", "u1", "topic_gap"),
        Message("assistant", "a1", "topic_gap"),
        Message("assistant", "a2", "topic_gap"),
        Message("user", "u2", "topic_gap"),
    ]
    messages = build_messages(system_prompt="Prompt", project=project, cfg=cfg)
    assert messages[1:] == [{"role": "user", "content": "u2"}]
    assert "Mentor: a2" in messages[0]["content"]
    assert "Earlier in this session (condensed)" in messages[0]["content"]


def test_digest_caps_lines_and_total_size() -> None:
    cfg = load_config()
    cfg = replace(cfg, context=replace(cfg.context, recent_messages=0))
    project = Project.new("Paper")
    project.messages = [Message("user", f"line {i} " + "x" * 500, "topic_gap") for i in range(20)]
    system = build_messages(system_prompt="Prompt", project=project, cfg=cfg)[0]["content"]
    digest = system.split("## Earlier in this session (condensed)\n", 1)[1]
    assert len(digest) <= 2000
    assert len(digest.splitlines()[-1]) <= 210
