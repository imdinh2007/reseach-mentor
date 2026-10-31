"""Pure helpers for a local literature search log and synthesis matrix."""

from __future__ import annotations

import csv
import io
import re

from mentor.scholar.base import usable_url
from mentor.textsafe import csv_safe, markdown_escape


def _clean(value: object) -> str:
    if value is None or (isinstance(value, str) and not value.strip()):
        return ""
    return " ".join(str(value).split())


def _cell(value: object) -> str:
    return markdown_escape(_clean(value))


def search_log_markdown(data: dict, databases: list[dict]) -> str:
    """Export the search decisions and run counts as readable methods notes."""
    by_id = {row["id"]: row for row in databases}
    lines = ["# Search log for your methods section", "", "## Databases searched"]
    selected = data.get("databases", [])
    lines.extend(f"- {_cell(by_id[x]['title'])}" for x in selected if x in by_id)
    years = [str(data.get(k)) for k in ("from_year", "to_year") if data.get(k)]
    lines.extend(
        ["", f"Date range: {_cell('–'.join(years) if years else 'not set')}", "", "## Inclusion criteria"]
    )
    lines.extend(f"- {_cell(_criterion_text(x))}" for x in data.get("inclusion", []))
    lines.extend(["", "## Exclusion criteria"])
    lines.extend(f"- {_cell(_criterion_text(x))}" for x in data.get("exclusion", []))
    lines.extend(["", "## Queries"])
    for row in data.get("search_log", []):
        title = by_id.get(row.get("database"), {}).get("title", row.get("database", ""))
        query = str(row.get("query", "")).replace("```", "'''")
        lines.extend([f"### {_cell(title)} · {_cell(row.get('date'))}", "```", query, "```"])
    lines.extend(["", "## Search runs", "| Database | Date | Results |", "|---|---|---:|"])
    for row in data.get("search_log", []):
        title = by_id.get(row.get("database"), {}).get("title", row.get("database", ""))
        lines.append(f"| {_cell(title)} | {_cell(row.get('date'))} | {_cell(row.get('results'))} |")
    return "\n".join(lines)


def _criterion_text(value: object) -> str:
    """Read either a saved criterion object or the original short string."""
    if isinstance(value, dict):
        value = value.get("text", "")
    return str(value or "")


def matrix_csv(sources: list[dict], themes: list[dict]) -> str:
    """Export matrix cells as spreadsheet-safe CSV."""
    fields = [
        "authors",
        "year",
        "title",
        "doi",
        "url",
        "venue",
        "checked",
        "method",
        "sample",
        "finding",
        "limitation",
    ]
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(fields + [f"theme: {x['name']}" for x in themes])
    for source in sources:
        row = [source.get(k, "") for k in fields]
        row[6] = "yes" if source.get("checked") else "no"
        row.extend(source.get("cells", {}).get(theme["id"], "") for theme in themes)
        writer.writerow([csv_safe(str(value)) for value in row])
    return output.getvalue()


def matrix_markdown(sources: list[dict], themes: list[dict]) -> str:
    """Render the matrix as one escaped Markdown table."""
    columns = [
        "Authors",
        "Year",
        "Title",
        "DOI",
        "Venue",
        "Checked",
        "Method",
        "Sample",
        "Finding",
        "Limitation",
        *[x["name"] for x in themes],
    ]
    rows = ["| " + " | ".join(_cell(x) for x in columns) + " |", "|" + "|".join("---" for _ in columns) + "|"]
    for source in sources:
        values = [source.get(k, "") for k in ("authors", "year", "title", "doi", "venue")]
        values += [
            "✓" if source.get("checked") else "(not yet checked)",
            source.get("method", ""),
            source.get("sample", ""),
            source.get("finding", ""),
            source.get("limitation", ""),
        ]
        values.extend(source.get("cells", {}).get(theme["id"], "") for theme in themes)
        rows.append("| " + " | ".join(_cell(x) for x in values) + " |")
    return "\n".join(rows)


def matrix_ris(sources: list[dict]) -> str:
    """Export checked bibliographic fields as safe RIS records."""
    records = []
    for source in sources:
        fields = [f"TY  - {'JOUR' if source.get('venue') else 'GEN'}"]
        for author in str(source.get("authors", "")).split(";"):
            author = _ris_value(author)
            if author and author.casefold() != "et al.":
                fields.append(f"AU  - {author}")
        for tag, key in (("TI", "title"), ("PY", "year"), ("JO", "venue"), ("DO", "doi")):
            value = _ris_value(source.get(key, ""))
            if value:
                fields.append(f"{tag}  - {value}")
        url = source.get("url", "")
        if isinstance(url, str) and usable_url(url):
            fields.append(f"UR  - {_ris_value(url)}")
        fields.append("ER  - ")
        records.append("\n".join(fields))
    return "\n\n".join(records)


def _ris_value(value: object) -> str:
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or "")).strip()


def theme_map(sources: list[dict], themes: list[dict], min_sources: int) -> dict:
    """Count source coverage and flag themes with sparse evidence."""
    result = []
    mapped_ids = set()
    for theme in themes:
        matching = [source for source in sources if _clean(source.get("cells", {}).get(theme["id"], ""))]
        mapped_ids.update(x["id"] for x in matching)
        result.append(
            {
                "id": theme["id"],
                "name": theme["name"],
                "count": len(matching),
                "checked": sum(bool(x.get("checked")) for x in matching),
                "sources": [source_label(x) for x in matching],
                "few": len(matching) < min_sources,
            }
        )
    return {"themes": result, "unmapped": [source_label(x) for x in sources if x.get("id") not in mapped_ids]}


def source_label(source: dict) -> str:
    """Build a compact source label from matrix fields."""
    author = str(source.get("authors", "")).split(";", 1)[0]
    return " ".join(x for x in (author, str(source.get("year", "")), source.get("title", "")) if x).strip()


def prisma_checks(counts: dict) -> list[dict]:
    """Return only consistency checks whose required counts are present."""
    rules = []

    def check(id_, needed, expected, actual):
        if all(isinstance(counts.get(k), int) and not isinstance(counts.get(k), bool) for k in needed):
            expected_value = expected() if callable(expected) else expected
            actual_value = actual() if callable(actual) else actual
            if actual_value != expected_value:
                rules.append({"id": id_, "expected": expected_value})

    def check_exceeds(id_, needed, allowed, actual):
        if (
            all(isinstance(counts.get(k), int) and not isinstance(counts.get(k), bool) for k in needed)
            and actual > allowed
        ):
            rules.append({"id": id_, "expected": allowed})

    identified_keys = ("databases", "registers")
    removed_keys = ("duplicates", "automation", "other_removed")
    counts_present = all(
        isinstance(counts.get(k), int) and not isinstance(counts.get(k), bool)
        for k in (*identified_keys, *removed_keys)
    )
    if counts_present and sum(counts[k] for k in removed_keys) > sum(counts[k] for k in identified_keys):
        rules.append({"id": "removed_too_many", "expected": sum(counts[k] for k in identified_keys)})
    if all(
        isinstance(counts.get(k), int) and not isinstance(counts.get(k), bool)
        for k in (*identified_keys, *removed_keys, "screened")
    ):
        expected = sum(counts[k] for k in identified_keys) - sum(counts[k] for k in removed_keys)
        check(
            "screened_mismatch", (*identified_keys, *removed_keys, "screened"), expected, counts["screened"]
        )
    check_exceeds(
        "excluded_too_many",
        ("screened", "screen_excluded"),
        counts.get("screened", 0),
        counts.get("screen_excluded", 0),
    )
    check(
        "sought_mismatch",
        ("screened", "screen_excluded", "sought"),
        lambda: counts["screened"] - counts["screen_excluded"],
        lambda: counts["sought"],
    )
    check_exceeds(
        "not_retrieved_too_many",
        ("sought", "not_retrieved"),
        counts.get("sought", 0),
        counts.get("not_retrieved", 0),
    )
    check(
        "assessed_mismatch",
        ("sought", "not_retrieved", "assessed"),
        lambda: counts["sought"] - counts["not_retrieved"],
        lambda: counts["assessed"],
    )
    reasons_value = counts.get("reasons", [])
    reasons = reasons_value if isinstance(reasons_value, list) else None
    reason_total = sum(
        x.get("n", 0)
        for x in (reasons or [])
        if isinstance(x, dict) and isinstance(x.get("n"), int) and not isinstance(x.get("n"), bool)
    )
    valid_reasons = isinstance(reasons, list) and bool(reasons) and all(
        isinstance(x, dict) and isinstance(x.get("n"), int) and not isinstance(x.get("n"), bool)
        for x in reasons
    )
    assessed_valid = isinstance(counts.get("assessed"), int) and not isinstance(
        counts.get("assessed"), bool
    )
    if valid_reasons and assessed_valid and reason_total > counts["assessed"]:
        rules.append({"id": "reasons_too_many", "expected": counts["assessed"]})
    reports_valid = isinstance(counts.get("reports"), int) and not isinstance(
        counts.get("reports"), bool
    )
    if "reasons" in counts and valid_reasons and reports_valid and assessed_valid:
        check(
            "reports_mismatch",
            ("assessed", "reports"),
            counts.get("assessed", 0) - reason_total,
            counts.get("reports"),
        )
    check_exceeds(
        "studies_gt_reports", ("studies", "reports"), counts.get("reports", 0), counts.get("studies", 0)
    )
    return rules


def prisma_markdown(counts: dict) -> str:
    """Export PRISMA counts without interpreting unset fields as zero."""
    fields = (
        "databases",
        "registers",
        "duplicates",
        "automation",
        "other_removed",
        "screened",
        "screen_excluded",
        "sought",
        "not_retrieved",
        "assessed",
        "studies",
        "reports",
    )
    lines = ["# PRISMA 2020 counts", ""]
    lines.extend(
        f"- {_cell(field.replace('_', ' ').title())}: {_cell(counts.get(field, 'not set'))}"
        for field in fields
    )
    lines.extend(["", "## Exclusion reasons"])
    for row in counts.get("reasons", []):
        lines.append(f"- {_cell(row.get('reason', ''))}: {_cell(row.get('n', 'not set'))}")
    return "\n".join(lines)
