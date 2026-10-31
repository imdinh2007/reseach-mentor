"""Prepare a compact chat marker and one-time draft excerpt."""

from mentor.files.extract import DraftPart
from mentor.i18n import translate


def draft_feedback_request(
    draft_name: str, part: DraftPart, part_count: int, ui_language: str
) -> tuple[str, str]:
    """Create the student's localized marker and the one-time model excerpt."""
    display = translate(
        ui_language,
        "draft.feedback_marker",
        name=draft_name,
        part=str(part.index),
        total=str(part_count),
        first=str(part.first_paragraph),
        last=str(part.last_paragraph),
        chars=f"{len(part.text):,}",
    )
    instruction = (
        "Please give feedback on this part of my draft for my current stage: structure, argument, "
        "clarity and academic tone. "
        "Give the 3–5 most important points, quote short phrases from the text, and do not rewrite it for me."
    )
    if ui_language == "vi":
        instruction += " Reply in Vietnamese; keep quotes and suggested wording in English."
    return display, f"{display}\n{instruction}\n\n<<<\n{part.text}\n>>>"


def strict_review_request(
    draft_name: str, part: DraftPart, part_count: int, criteria: list[str], ui_language: str
) -> tuple[str, str]:
    """Build one strict review prompt containing only the selected draft part."""
    display = translate(
        ui_language,
        "draft.feedback_marker",
        name=draft_name,
        part=str(part.index),
        total=str(part_count),
        first=str(part.first_paragraph),
        last=str(part.last_paragraph),
        chars=f"{len(part.text):,}",
    )
    allowed = {"novelty", "contribution", "rigour", "claims", "limitations", "clarity", "references"}
    selected = [item for item in criteria if isinstance(item, str) and item in allowed]
    names = ", ".join(selected) if selected else "the selected review criteria"
    instruction = (
        f"Review this manuscript excerpt strictly against these criteria: {names}. "
        "Identify the 3–6 most serious problems. For each, name its criterion and quote a short phrase. "
        "Do not rewrite the text."
    )
    if ui_language == "vi":
        instruction += " Reply in Vietnamese; keep quotes in English."
    return display, f"{instruction}\n\n<<<\n{part.text}\n>>>"
