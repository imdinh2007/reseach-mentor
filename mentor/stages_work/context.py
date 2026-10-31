"""Build the small, decision-only context line shared with the mentor."""

from __future__ import annotations


def stage_work_line(project, cfg) -> str:
    """Return selected stage decisions only, bounded by the configured context cap."""
    topic = project.stage_work.get("topic_gap", {})
    questions = project.stage_work.get("research_questions", {})
    parts = []
    for label, value, cap in (
        ("Focused topic", topic.get("focused_topic", ""), 90),
        ("gap", topic.get("gap_statement", ""), 140),
        ("main RQ", questions.get("main_rq", ""), 140),
    ):
        if isinstance(value, str) and value.strip():
            parts.append(f"{label}: {' '.join(value.split())[:cap]}")
    sub = questions.get("sub_rqs", [])
    if isinstance(sub, list):
        sub_text = " | ".join(
            " ".join(value.split())
            for row in sub
            if isinstance(row, (str, dict))
            for value in [row if isinstance(row, str) else row.get("text", "")]
            if isinstance(value, str) and value.strip()
        )
        if sub_text:
            parts.append(f"sub-RQs: {sub_text[:120]}")
    paper_type = project.stage_work.get("outline", {}).get("paper_type", "")
    if isinstance(paper_type, str) and paper_type.strip():
        from mentor.stages_work.content import load_paper_types

        title = next((row["title"] for row in load_paper_types() if row["id"] == paper_type), "")
        if title:
            parts.append(f"paper type: {' '.join(title.split())[:40]}")
    headings = [
        " ".join(x.get("heading", "").split())
        for x in project.stage_work.get("outline", {}).get("sections", [])
        if isinstance(x, dict) and isinstance(x.get("heading"), str) and x["heading"].strip()
    ]
    if headings:
        parts.append(f"outline: {' | '.join(headings)[:100]}")
    line = "; ".join(parts)
    cap = cfg.stages.context_chars
    return line if len(line) <= cap else line[: max(0, cap - 1)].rstrip() + "…"
