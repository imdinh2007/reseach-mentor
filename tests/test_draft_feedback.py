from mentor.config import load_config
from mentor.files.extract import DraftPart
from mentor.llm.context import build_messages
from mentor.models import Message, Project
from mentor.writing.feedback import draft_feedback_request, strict_review_request


def test_feedback_marker_and_excerpt_language():
    part = DraftPart(2, 13, 14, "Selected excerpt")
    display, model = draft_feedback_request("draft.docx", part, 4, "vi")
    assert "draft.docx" in display and "13–14" in display
    assert "Selected excerpt" in model
    assert "Reply in Vietnamese" in model
    assert "chat history" not in model.lower()
    _, english = draft_feedback_request("draft.docx", part, 4, "en")
    assert "Reply in Vietnamese" not in english


def test_strict_review_contains_only_fixed_instruction_and_one_part():
    part = DraftPart(2, 4, 5, "Chosen part only")
    display, model = strict_review_request("secret-name.docx", part, 3, ["novelty", "claims"], "vi")
    assert "secret-name.docx" in display
    assert "novelty, claims" in model
    assert "3–6" in model and "Chosen part only" in model
    assert "secret-name" not in model
    assert "project" not in model.lower()


def test_build_messages_override_only_replaces_latest_user_message():
    project = Project.new("Test")
    project.messages = [
        Message("user", "Earlier question", project.current_stage_id),
        Message("assistant", "Answer", project.current_stage_id),
        Message("user", "📎 Feedback marker", project.current_stage_id),
    ]
    cfg = load_config()
    overridden = build_messages(
        system_prompt="System", project=project, cfg=cfg, latest_user_override="Marker plus excerpt"
    )
    assert overridden[-1] == {"role": "user", "content": "Marker plus excerpt"}
    assert overridden[-2] == {"role": "assistant", "content": "Answer"}
    default = build_messages(system_prompt="System", project=project, cfg=cfg)
    assert default[-1]["content"] == "📎 Feedback marker"

    project.messages[-1] = Message("assistant", "Latest assistant", project.current_stage_id)
    untouched = build_messages(
        system_prompt="System", project=project, cfg=cfg, latest_user_override="Must not replace"
    )
    assert untouched[-1]["content"] == "Latest assistant"
