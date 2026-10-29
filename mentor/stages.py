"""The ordered workflow that guides a paper from idea to submission."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Stage:
    """One named stage in the paper mentoring workflow."""

    id: str
    number: int
    title: str
    icon: str
    summary: str


STAGES = (
    Stage("topic_gap", 1, "Topic & research gap", "lightbulb", "Find a focused topic and a meaningful gap."),
    Stage(
        "research_questions",
        2,
        "Research questions",
        "quiz",
        "Turn the gap into clear, answerable questions.",
    ),
    Stage(
        "literature_review",
        3,
        "Literature review",
        "menu_book",
        "Organize relevant sources into a clear review.",
    ),
    Stage("methodology", 4, "Methodology", "science", "Choose methods that fit the research questions."),
    Stage("outline", 5, "Outline", "account_tree", "Plan a structure suited to the paper type."),
    Stage("drafting", 6, "Drafting", "edit_note", "Build the paper section by section."),
    Stage("revision", 7, "Revision", "rate_review", "Strengthen clarity, logic, and academic tone."),
    Stage("submission", 8, "Submission", "send", "Prepare the paper for a suitable journal."),
)
STAGE_IDS = tuple(stage.id for stage in STAGES)


def stage_by_id(stage_id: str) -> Stage:
    """Return a stage by its stable id, preserving the bad id in errors."""
    for stage in STAGES:
        if stage.id == stage_id:
            return stage
    raise KeyError(stage_id)
