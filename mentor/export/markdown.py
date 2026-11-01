"""A readable, offline Markdown copy of one project."""

import json
from datetime import UTC, datetime
from pathlib import Path

from mentor.i18n import translate
from mentor.models import Project
from mentor.stages import STAGES
from mentor.textsafe import markdown_escape


def project_to_markdown(project: Project, language: str, *, now: datetime | None = None) -> str:
    def label(key: str) -> str:
        return translate(language, f"export.{key}")

    level = translate(language, f"level.{project.details.level}") if project.details.level else ""
    lines = [
        f"# {markdown_escape(project.name).replace(chr(10), ' ')}",
        "",
        f"**{label('field')}:** {project.details.field}",
        f"**{label('topic')}:** {project.details.topic}",
        f"**{label('level')}:** {level}",
        f"**{label('journal')}:** {project.details.target_journal}",
        f"**{label('deadline')}:** "
        f"{project.details.deadline.isoformat() if project.details.deadline else ''}",
        f"**{label('progress')}:** {project.overall_progress()}%",
    ]
    for stage in STAGES:
        title = translate(language, f"stage.{stage.id}.title")
        lines.append(f"{stage.number}. {title} — {project.stage_progress.get(stage.id, 0)}%")
    stamp = (now or datetime.now(UTC)).astimezone(UTC).isoformat()
    lines += ["", f"**{label('exported')}:** {stamp}"]
    if project.memory_summary:
        lines += ["", f"## {label('memory')}", "", project.memory_summary]
        if project.memory_updated_at:
            lines.append(f"{label('memory_updated')}: {project.memory_updated_at}")
    if project.references:
        lines += ["", f"## {label('references')}"]
        for ref in project.references:
            title = markdown_escape(ref.title).replace("\n", " ")
            lines += [
                "",
                f"### {title}",
                f"{label('venue')}: {markdown_escape(ref.venue)} · {label('year')}: {ref.year or ''}",
                f"DOI/URL: {markdown_escape(ref.doi or ref.url)}",
                f"{label('license')}: {markdown_escape(ref.license)}",
                ref.structure_summary,
            ]
    lines += ["", f"## {label('stage_work')}"]
    work = project.stage_work
    literature = work.get("literature_review", {})
    if literature:
        from mentor.stages_work.literature import matrix_markdown, prisma_markdown, search_log_markdown

        db_file = Path(__file__).resolve().parents[2] / "data/stages/databases.json"
        try:
            databases = json.loads(db_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            databases = []
        if literature.get("search_log"):
            lines += ["", search_log_markdown(literature, databases)]
        if literature.get("sources"):
            lines += ["", matrix_markdown(literature.get("sources", []), literature.get("themes", []))]
        if literature.get("prisma"):
            lines += ["", prisma_markdown(literature["prisma"])]
        criteria = {
            key: literature[key]
            for key in ("inclusion", "exclusion", "from_year", "to_year")
            if literature.get(key)
        }
        if criteria:
            lines += ["", f"**{label('work_criteria')}:** {json.dumps(criteria, ensure_ascii=False)}"]
        for key in ("databases",):
            if literature.get(key):
                titles = {row.get("id"): row.get("title", row.get("id", "")) for row in databases}
                selected = [titles.get(value, value) for value in literature[key]]
                lines += [
                    "",
                    f"**{label('work_databases')}:** {json.dumps(selected, ensure_ascii=False)}",
                ]
    if work.get("outline"):
        from mentor.stages_work.outline import outline_markdown

        lines += ["", outline_markdown(project)]
    revision = work.get("revision", {})
    if revision:
        from mentor.stages_work.revision import response_table_markdown, revision_log_markdown

        if revision.get("log"):
            lines += ["", revision_log_markdown(revision["log"])]
        if revision.get("responses"):
            lines += ["", response_table_markdown(revision["responses"])]
        for key in ("diagnostics", "citation_check", "reviewer_ticks"):
            if revision.get(key):
                lines += [
                    "",
                    f"**{label('work_' + key)}:**",
                    "",
                    "```json",
                    json.dumps(revision[key], ensure_ascii=False, indent=2),
                    "```",
                ]
    if work.get("submission"):
        from mentor.stages_work.submission import submission_markdown

        lines += ["", submission_markdown(work)]
    exported = {"literature_review", "outline", "revision", "submission"}
    for key, value in work.items():
        if value and key not in exported:
            lines += [
                "",
                f"### {markdown_escape(key)}",
                "",
                "```json",
                json.dumps(value, ensure_ascii=False, indent=2),
                "```",
            ]
    wrote_conversation = False
    for stage in STAGES:
        messages = [message for message in project.messages if message.stage_id == stage.id]
        if not messages:
            continue
        if not wrote_conversation:
            lines += ["", f"## {label('conversation')}"]
            wrote_conversation = True
        lines += ["", f"### {stage.number}. {translate(language, f'stage.{stage.id}.title')}"]
        for message in messages:
            if message.role == "notice":
                lines += ["", f"_{message.content}_"]
            else:
                role = label("you") if message.role == "user" else label("mentor")
                lines += ["", f"**{role}** · {message.created_at}", "", message.content]
    return "\n".join(lines).rstrip() + "\n"
