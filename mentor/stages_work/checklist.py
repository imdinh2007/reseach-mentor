"""Automatic checklist rules derived from saved stage work."""

from __future__ import annotations

from mentor.stages_work.questions import check_question, question_check_slots
from mentor.stages_work.topic import check_gap_statement, check_topic

AUTO_RULES = {
    "focused_topic_ok",
    "keywords_ready",
    "papers_noted",
    "gap_statement_ok",
    "main_rq_ok",
    "sub_rqs_set",
    "finer_done",
    "hypotheses_set",
}


def auto_done(rule: str, project) -> bool:
    """Evaluate one known completion rule using only saved student work."""
    topic = project.stage_work.get("topic_gap", {})
    rq = project.stage_work.get("research_questions", {})
    if rule == "focused_topic_ok":
        return bool(topic.get("focused_topic")) and not check_topic(topic.get("focused_topic", ""), topic)
    if rule == "keywords_ready":
        return (
            sum(bool(item.get("main")) for item in topic.get("concepts", []) if isinstance(item, dict)) >= 2
        )
    if rule == "papers_noted":
        return len(topic.get("gap_notes", [])) >= 3
    if rule == "gap_statement_ok":
        slots = {**topic, "context": topic.get("gap_context", "")}
        return bool(topic.get("gap_statement")) and not check_gap_statement(
            topic.get("gap_statement", ""), slots
        )
    if rule == "main_rq_ok":
        slots = question_check_slots(rq.get("framework"), rq.get("slots", {}))
        return bool(rq.get("main_rq")) and not check_question(rq.get("main_rq", ""), slots)
    if rule == "sub_rqs_set":
        return any(
            (isinstance(item, str) and item.strip())
            or (isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip())
            for item in rq.get("sub_rqs", [])
        )
    if rule == "finer_done":
        return all(
            rq.get("finer", {}).get(key)
            for key in ("feasible", "interesting", "novel", "ethical", "relevant")
        )
    if rule == "hypotheses_set":
        if not rq.get("main_rq", "").strip():
            return False
        if rq.get("main_rq_type") not in {"comparative", "relational", "causal_effect"}:
            return True
        values = rq.get("hypotheses", {})
        return bool(values.get("h1") and values.get("h0"))
    return False
