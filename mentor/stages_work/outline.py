"""Pure helpers for paper-type outlines, word budgets, and local checks."""

from __future__ import annotations

from mentor.textsafe import markdown_escape


def effective_budget_source(saved: str | None, available: bool) -> str:
    """Use reference shares only when references are available."""
    return "references" if saved == "references" and available else "guide"


def section_lookup(types: list[dict], paper_type: str | None) -> dict[str, dict]:
    """Return only the selected paper type's sections, avoiding shared-id collisions."""
    selected = next((item for item in types if item.get("id") == paper_type), None)
    return {section["id"]: section for section in selected["sections"]} if selected else {}


def shares_from_structures(type_sections: list[dict], structures: list[dict]) -> dict[str, float] | None:
    """Average section proportions from full structures, adjusted to guide totals."""
    usable = []
    guide = {row["id"]: float(row["share"]) for row in type_sections}
    for structure in structures:
        level = structure.get("level") if isinstance(structure, dict) else getattr(structure, "level", "")
        sections = (
            structure.get("sections", [])
            if isinstance(structure, dict)
            else getattr(structure, "sections", [])
        )
        if level != "full":
            continue
        counts = {row["id"]: 0 for row in type_sections}
        for section in sections:
            role = section.get("role")
            roles = {role} if isinstance(role, str) else set(role or [])
            words = section.get("words", 0)
            if not isinstance(words, (int, float)) or isinstance(words, bool) or words <= 0:
                continue
            for target in type_sections:
                accepted = (
                    set(target.get("role", []))
                    if isinstance(target.get("role"), list)
                    else {target.get("role")}
                )
                if roles & accepted:
                    counts[target["id"]] += words
                    break
        total = sum(counts.values())
        if total:
            usable.append({key: value / total for key, value in counts.items()})
    if not usable:
        return None
    average = {key: sum(row[key] for row in usable) / len(usable) for key in guide}
    observed = {key for key, value in average.items() if value > 0}
    guide_observed = sum(guide[key] for key in observed)
    final = {key: average[key] * guide_observed if key in observed else guide[key] for key in guide}
    total = sum(final.values())
    return {key: value * 100 / total for key, value in final.items()}


def word_budget(limit: int, shares: dict[str, float], order: list[str]) -> dict[str, int]:
    """Allocate an exact word total using largest remainders and stable ties."""
    if limit <= 0:
        return {}
    raw = {key: limit * float(shares.get(key, 0)) / 100 for key in order}
    values = {key: int(raw[key]) for key in order}
    remaining = limit - sum(values.values())
    tie = {key: i for i, key in enumerate(order)}
    for key in sorted(order, key=lambda k: (-(raw[k] - values[k]), tie[k]))[:remaining]:
        values[key] += 1
    return values


def outline_issues(
    sections: list[dict], types: list[dict], matrix_ids: set[str], word_limit: int = 0
) -> list[dict]:
    """Find local outline problems, staying silent when the relevant field is empty."""
    issues = []
    headings = [
        " ".join(str(x.get("heading", "")).split()).casefold()
        for x in sections
        if str(x.get("heading", "")).strip()
    ]
    if len(headings) != len(set(headings)):
        issues.append({"id": "duplicate_heading"})
    total = sum(x.get("target_words", 0) for x in sections if isinstance(x.get("target_words"), int))
    if word_limit > 0 and total > word_limit:
        issues.append({"id": "over_budget", "total": total, "limit": word_limit})
    for section in sections:
        if not str(section.get("heading", "")).strip():
            continue
        claims = [
            claim for claim in section.get("claims", []) if str(claim.get("text", "")).strip()
        ]
        if not claims:
            issues.append({"id": "no_claims", "section_id": section.get("id")})
        type_section = next(
            (
                x
                for item in types
                for x in item.get("sections", [])
                if x["id"] == section.get("type_section_id")
            ),
            {},
        )
        role = type_section.get("role", [])
        roles = {role} if isinstance(role, str) else set(role)
        if roles & {"introduction", "background", "literature review", "discussion"}:
            for claim in claims:
                if not (set(claim.get("sources", [])) & matrix_ids):
                    issues.append(
                        {"id": "unlinked_claim", "section_id": section.get("id"), "claim_id": claim.get("id")}
                    )
    return issues


def outline_markdown(project) -> str:
    """Export the student's current outline with source labels and figure plans."""
    out = project.stage_work.get("outline", {})
    title = (
        project.stage_work.get("topic_gap", {}).get("focused_topic")
        or project.name
        or project.details.topic
        or "Research paper"
    )
    types = {}
    try:
        from mentor.stages_work.content import load_paper_types

        types = {x["id"]: x["title"] for x in load_paper_types()}
    except (ValueError, OSError):
        pass
    sources = {x["id"]: x for x in project.stage_work.get("literature_review", {}).get("sources", [])}
    lines = [
        f"# {markdown_escape(title)}",
        "",
        f"Paper type: {markdown_escape(types.get(out.get('paper_type'), out.get('paper_type', 'not set')))}",
        f"Word limit: {out.get('word_limit') or 'not set'}",
        "",
    ]
    for section in out.get("sections", []):
        heading = markdown_escape(section.get("heading", "Untitled section"))
        lines.extend([f"## {heading} (≈ {section.get('target_words', 0)} words)"])
        for claim in section.get("claims", []):
            labels = [
                " ".join(
                    x
                    for x in (
                        str(sources[x].get("authors", "")).split(";", 1)[0],
                        str(sources[x].get("year", "")),
                    )
                    if x
                )
                for x in claim.get("sources", [])
                if x in sources
            ]
            lines.append(
                f"- {markdown_escape(claim.get('text', ''))}"
                + (f" [{markdown_escape('; '.join(labels))}]" if labels else "")
            )
        for figure in section.get("figures", []):
            figure_label = markdown_escape(figure.get("kind", "figure").title())
            caption = markdown_escape(figure.get("caption", ""))
            lines.append(f"  - {figure_label}: {caption}")
        lines.append("")
    return "\n".join(lines).rstrip()
