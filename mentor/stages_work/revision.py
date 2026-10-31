"""Plain-text exports for revision history and reviewer responses."""

from mentor.textsafe import markdown_escape

_REVIEWERS = {*[f"R{i}" for i in range(1, 10)], "Editor"}


def _reviewer(row):
    value = row.get("reviewer")
    return value if isinstance(value, str) and value in _REVIEWERS else "Editor"


def revision_log_markdown(rows):
    """Export saved revision entries without allowing text to add Markdown syntax."""
    lines = ["# Revision log", ""]
    for row in rows:
        lines.extend(
            [
                f"## {markdown_escape(row.get('date', ''))} · {markdown_escape(row.get('section', ''))}",
                f"- Change: {markdown_escape(row.get('change', ''))}",
                f"- Reason: {markdown_escape(row.get('reason', ''))}",
                "",
            ]
        )
    return "\n".join(lines)


def response_table_markdown(rows):
    """Group reviewer comments and escape each student-written field."""
    lines = ["# Response to reviewers", ""]
    reviewers = dict.fromkeys(_reviewer(row) for row in rows)
    for reviewer in reviewers:
        lines.extend([f"## {markdown_escape(reviewer)}", ""])
        matching = [
            row for row in rows
            if _reviewer(row) == reviewer
        ]
        for index, row in enumerate(matching, 1):
            lines.extend(
                [
                    f"{index}. **Comment:** {markdown_escape(row.get('comment', ''))}",
                    f"   **Response:** {markdown_escape(row.get('response', ''))}",
                    "   **Change:** "
                    f"{markdown_escape(row.get('change', ''))} "
                    f"({markdown_escape(row.get('location', ''))})",
                    "",
                ]
            )
    return "\n".join(lines)
