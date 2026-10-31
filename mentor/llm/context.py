"""Build the compact system and chat messages sent for one conversation turn."""

from __future__ import annotations

from mentor.config import AppConfig
from mentor.models import LEVELS, Project
from mentor.stages import stage_by_id


def _digest_line(role: str, content: str) -> str:
    compact = " ".join(content.split())
    if len(compact) > 200:
        compact = compact[:199].rstrip() + "…"
    return f"{role}: {compact}"


def _digest(messages: list[dict[str, str]]) -> str:
    lines = [
        _digest_line("Student" if msg["role"] == "user" else "Mentor", msg["content"]) for msg in messages
    ]
    kept: list[str] = []
    total = 0
    # Keep the newest digest lines when the compact history reaches its cap.
    for line in reversed(lines):
        extra = len(line) + (1 if kept else 0)
        if total + extra > 2000:
            break
        kept.append(line)
        total += extra
    return "\n".join(reversed(kept))


def build_messages(
    *, system_prompt: str, project: Project, cfg: AppConfig, latest_user_override: str | None = None
) -> list[dict[str, str]]:
    """Build a bounded context without doing I/O or making model calls."""
    sections: list[str] = []
    if project.memory_summary.strip():
        updated = project.memory_updated_at or "unknown"
        sections.append(f"## Project memory (updated {updated})\n{project.memory_summary.strip()}")

    details = project.details
    detail_lines = [
        f"Field: {details.field.strip() or 'not provided yet'}",
        f"Topic: {details.topic.strip() or 'not provided yet'}",
        f"Level: {LEVELS.get(details.level, 'not provided yet')}",
        f"Target journal: {details.target_journal.strip() or 'not provided yet'}",
        f"Deadline: {details.deadline.isoformat() if details.deadline else 'not provided yet'}",
    ]
    sections.append("## Project details\n" + "\n".join(detail_lines))

    stage = stage_by_id(project.current_stage_id)
    sections.append(f"## Current stage: {stage.number} of 8 — {stage.title}\n{stage.summary}")

    from mentor.stages_work.context import stage_work_line

    stage_work = stage_work_line(project, cfg)
    if stage_work:
        sections.append("## Stage work\n" + stage_work)

    plan = project.methods
    if (
        plan.approach
        or plan.design_id
        or plan.test_id
        or plan.power
        or plan.qual_approach_id
        or plan.mixed_design_id
    ):
        from mentor.methods.content import load_designs, load_tests

        designs = {item.id: item.title for item in load_designs()}
        tests = {item.id: item.title for item in load_tests()}
        parts = [f"Approach: {plan.approach}" if plan.approach else ""]
        if plan.qual_approach_id:
            from mentor.methods.content import load_approaches

            title = next((x["title"] for x in load_approaches() if x["id"] == plan.qual_approach_id), "")
            if title:
                parts.append(f"qualitative approach: {title.lower()}")
        if plan.mixed_design_id:
            from mentor.methods.content import load_mixed

            title = next((x["title"] for x in load_mixed() if x["id"] == plan.mixed_design_id), "")
            if title:
                parts.append(f"mixed design: {title.lower()}")
        if plan.design_id:
            parts.append(f"design: {designs.get(plan.design_id, plan.design_id)}")
        if plan.test_id:
            parts.append(f"test: {tests.get(plan.test_id, plan.test_id)}")
        if plan.power:
            latest = plan.power[-1]
            sample = (
                latest.get("n_complete")
                if latest.get("kind") == "survey_proportion"
                else latest.get("n_total") or latest.get("n_per_group")
            )
            if isinstance(sample, int) and not isinstance(sample, bool):
                parts.append(f"planned sample: {sample}")
        line = "; ".join(part for part in parts if part)
        cap = cfg.methods.context_chars
        if len(line) > cap:
            line = line[: max(0, cap - 1)].rstrip() + "…"
        sections.append("## Methods Lab plan\n" + line)

    if project.references:
        ref_lines = [
            "Use for structure, style and rhetorical moves only — never as facts or wording to copy."
        ]
        for reference in project.references:
            limit = cfg.context.reference_summary_max_chars
            # Bound metadata too, so user-controlled titles and links cannot swamp the capped structures.
            title = reference.title[:250]
            source = reference.source[:100]
            license_name = reference.license[:100]
            url = reference.url[:500]
            summary = reference.structure_summary
            if len(summary) > limit:
                summary = summary[: max(0, limit - 1)].rstrip() + "…"
            ref_lines.append(
                f"- {title} | source: {source} | license: {license_name} | url: {url} | structure: {summary}"
            )
        sections.append("## Reference article structures\n" + "\n".join(ref_lines))

    # This index marks the first message in the current session after a memory refresh.
    history = [
        {"role": message.role, "content": message.content}
        for message in project.messages[project.context_start_index :]
        if message.role in {"user", "assistant"}
    ]
    window_size = max(0, cfg.context.recent_messages)
    recent = history[-window_size:] if window_size else []
    if recent and recent[0]["role"] == "assistant":
        recent = recent[1:]
    if latest_user_override is not None and recent and recent[-1]["role"] == "user":
        recent = [*recent[:-1], {"role": "user", "content": latest_user_override}]
    condensed_count = len(history) - len(recent)
    if condensed_count:
        condensed = _digest(history[:condensed_count])
        if condensed:
            sections.append("## Earlier in this session (condensed)\n" + condensed)

    system_content = system_prompt
    if sections:
        system_content += "\n\n" + "\n\n".join(sections)
    return [{"role": "system", "content": system_content}, *recent]
