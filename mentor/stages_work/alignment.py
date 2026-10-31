"""Local rule checks between a question type and a methods plan."""

from __future__ import annotations


def alignment_status(
    rq_type: str | None,
    approach: str | None,
    design_id: str | None,
    mixed_design_id: str | None,
    rules: list[dict],
) -> dict:
    """Return matching alignment rules and missing inputs, without an LLM call."""
    missing = []
    if not rq_type:
        missing.append("rq")
    if not approach:
        missing.append("approach")
    if missing:
        return {"missing": missing, "results": []}
    matches = []
    for rule in rules:
        if rule.get("needs_empty") and (rule["needs_empty"] == "mixed_design_id" and mixed_design_id):
            continue
        if "all" not in rule.get("rq_types", []) and rq_type not in rule.get("rq_types", []):
            continue
        if rule.get("approaches") and approach not in rule["approaches"]:
            continue
        design_filter = rule.get("designs", [])
        actual_design = mixed_design_id if approach == "mixed" else design_id
        if design_filter and actual_design not in design_filter:
            continue
        matches.append({"id": rule["id"], "level": rule["level"]})
    if not matches:
        matches = [{"id": "no_conflict", "level": "ok"}]
    order = {"warning": 0, "info": 1, "ok": 2}
    file_order = {row["id"]: index for index, row in enumerate(rules)}
    matches.sort(key=lambda x: (order[x["level"]], file_order.get(x["id"], len(rules))))
    return {"missing": [], "results": matches}
