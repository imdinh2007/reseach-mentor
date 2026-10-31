"""Automatic checklist rules derived from saved stage work."""

from __future__ import annotations

from mentor.stages_work.alignment import alignment_status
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
    "search_strategy_set",
    "matrix_ready",
    "sources_checked",
    "themes_mapped",
    "approach_chosen",
    "design_chosen",
    "analysis_planned",
    "design_aligned",
    "paper_type_set",
    "outline_sections",
    "word_budget_set",
    "claims_linked",
    "sections_drafted",
    "moves_checked",
    "writing_logged",
    "diagnostics_run",
    "citations_checked",
    "revision_logged",
    "journal_fit_done",
    "abstract_checked",
    "declarations_done",
}


def auto_done(rule: str, project) -> bool:
    """Evaluate one known completion rule using only saved student work."""
    topic = project.stage_work.get("topic_gap", {})
    rq = project.stage_work.get("research_questions", {})
    lit = project.stage_work.get("literature_review", {})
    out = project.stage_work.get("outline", {})
    drafting = project.stage_work.get("drafting", {})
    revision = project.stage_work.get("revision", {})
    submission = project.stage_work.get("submission", {})
    plan = project.methods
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
    if rule == "search_strategy_set":

        def has_criterion(rows):
            if not isinstance(rows, list):
                return False
            return any(
                isinstance(value, str) and bool(value.strip())
                for row in rows
                for value in [row.get("text") if isinstance(row, dict) else row]
            )

        return (
            auto_done("keywords_ready", project)
            and bool(lit.get("databases"))
            and has_criterion(lit.get("inclusion", []))
            and has_criterion(lit.get("exclusion", []))
        )
    if rule == "matrix_ready":
        return sum(bool(x.get("finding", "").strip()) for x in lit.get("sources", [])) >= 5
    if rule == "sources_checked":
        return bool(lit.get("sources")) and all(x.get("checked") is True for x in lit["sources"])
    if rule == "themes_mapped":
        return len(lit.get("themes", [])) >= 2 and all(
            any(str(s.get("cells", {}).get(t.get("id"), "")).strip() for s in lit.get("sources", []))
            for t in lit["themes"]
        )
    if rule == "approach_chosen":
        return bool(plan.approach)
    if rule == "design_chosen":
        return bool(plan.design_id or plan.mixed_design_id)
    if rule == "analysis_planned":
        return bool(plan.test_id or plan.qual_approach_id)
    if rule == "design_aligned":
        from mentor.stages_work.content import load_alignment_rules

        result = alignment_status(
            rq.get("main_rq_type"),
            plan.approach,
            plan.design_id,
            plan.mixed_design_id,
            load_alignment_rules(),
        )
        return not result["missing"] and not any(x["level"] == "warning" for x in result["results"])
    if rule == "paper_type_set":
        from mentor.stages_work.content import load_paper_types

        return out.get("paper_type") in {x["id"] for x in load_paper_types()}
    if rule == "outline_sections":
        return sum(bool(x.get("heading", "").strip()) for x in out.get("sections", [])) >= 3
    if rule == "word_budget_set":
        sections = out.get("sections", [])
        return bool(
            out.get("word_limit", 0) > 0 and sections and all(x.get("target_words", 0) > 0 for x in sections)
        )
    if rule == "claims_linked":
        from mentor.stages_work.content import load_paper_types

        type_row = next((x for x in load_paper_types() if x["id"] == out.get("paper_type")), {})
        roles = {s["id"]: s.get("role", []) for s in type_row.get("sections", [])}
        source_ids = {x["id"] for x in lit.get("sources", [])}
        for section in out.get("sections", []):
            if not section.get("heading", "").strip():
                continue
            claims = [claim for claim in section.get("claims", []) if str(claim.get("text", "")).strip()]
            if not claims:
                return False
            role = roles.get(section.get("type_section_id"), [])
            role = {role} if isinstance(role, str) else set(role)
            if role & {"introduction", "background", "literature review", "discussion"} and any(
                not (set(c.get("sources", [])) & source_ids) for c in claims
            ):
                return False
        return any(section.get("heading", "").strip() for section in out.get("sections", []))
    if rule == "sections_drafted":
        sections = out.get("sections", [])
        tracker = drafting.get("tracker", {})
        return bool(sections) and all(
            tracker.get(s.get("id"), {}).get("current_words", 0) > 0 for s in sections
        )
    if rule == "moves_checked":
        from mentor.stages_work.content import section_moves
        typed = [
            s
            for s in out.get("sections", [])
            if drafting.get("tracker", {}).get(s.get("id"), {}).get("current_words", 0) > 0
        ]
        available = [
            (
                section,
                section_moves(
                    section,
                    out.get("paper_type"),
                    drafting.get("section_functions", {}).get(section.get("id")),
                ),
            )
            for section in typed
        ]
        available = [(s, moves) for s, moves in available if moves]
        return bool(available) and all(
            set(drafting.get("moves", {}).get(section["id"], [])) >= set(range(len(moves)))
            for section, moves in available
        )
    if rule == "writing_logged":
        return bool(drafting.get("log"))
    if rule == "diagnostics_run":
        return bool(revision.get("diagnostics"))
    if rule == "citations_checked":
        return bool(revision.get("citation_check"))
    if rule == "revision_logged":
        return bool(revision.get("log"))
    if rule == "journal_fit_done":
        journal = submission.get("journal", {})
        checks = journal.get("checks", {})
        import json
        from pathlib import Path
        definitions = json.loads(
            (Path(__file__).resolve().parents[2] / "data/stages/journal_fit.json").read_text()
        )
        return bool(journal.get("name")) and all(
            checks.get(item["id"]) is True for item in definitions
        )
    if rule == "abstract_checked":
        return bool(submission.get("abstract")) and not any(
            x.get("level") == "error"
            for x in __import__("mentor.stages_work.submission", fromlist=["check_abstract"])
            .check_abstract(
                submission.get("abstract", ""),
                submission.get("abstract_word_limit", 250),
                submission.get("structured", False),
            )
            .get("issues", [])
        )
    if rule == "declarations_done":
        import json
        from pathlib import Path
        definitions = json.loads(
            (Path(__file__).resolve().parents[2] / "data/stages/declarations.json").read_text()
        )
        rows = {x.get("id"): x for x in submission.get("declarations", []) if isinstance(x, dict)}
        return bool(definitions) and all(
            rows.get(item["id"], {}).get("status") in {"done", "na"} for item in definitions
        )
    return False
