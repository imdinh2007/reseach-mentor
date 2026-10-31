"""Local questionnaire wording checks, reverse coding, reliability, and exports."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass

import pandas as pd

from mentor.textsafe import csv_safe, markdown_escape


@dataclass(frozen=True)
class LintIssue:
    kind: str
    span: tuple[int, int] | None = None


_LEADING = re.compile(r"\b(?:don't you agree|wouldn't you|obviously|surely)\b", re.I)
_ABSOLUTE = re.compile(r"\b(?:always|never|all|every|none|everyone|no one)\b", re.I)
_NEGATIVE = re.compile(r"\b(?:not|never|no|isn't|aren't|didn't|cannot|can't)\b", re.I)
_JARGON_ALLOW = {"I", "US", "UK", "WHO", "NASA", "DNA", "HIV"}
_EXPERIENCE = re.compile(r"\b(?:your supervisor|your manager|your children|if you|when you used)\b", re.I)


def lint_item(text: str, scale: dict[str, object] | None = None) -> list[LintIssue]:
    """Flag likely item-writing issues; conjunction checks are deliberately heuristic."""
    issues: list[LintIssue] = []
    words = list(re.finditer(r"\b[\w'-]+\b", text))
    lower = text.lower()
    joins = list(re.finditer(r"\b(?:and|or)\b", text, re.I))
    if len(joins) and ("," in text or " and " in lower or " or " in lower) and len(words) >= 8:
        issues.append(LintIssue("double_barrelled", (joins[0].start(), joins[0].end())))
    if _NEGATIVE.search(text):
        issues.append(LintIssue("negative", (_NEGATIVE.search(text).start(), _NEGATIVE.search(text).end())))
    if _LEADING.search(text):
        match = _LEADING.search(text)
        issues.append(LintIssue("leading", (match.start(), match.end())))
    if _ABSOLUTE.search(text):
        match = _ABSOLUTE.search(text)
        issues.append(LintIssue("absolute", (match.start(), match.end())))
    if len(words) > 25:
        issues.append(LintIssue("too_long"))
    for match in re.finditer(r"\b[A-Z]{2,}\b", text):
        if match.group() not in _JARGON_ALLOW:
            issues.append(LintIssue("jargon", (match.start(), match.end())))
    if scale and not scale.get("na") and _EXPERIENCE.search(text):
        match = _EXPERIENCE.search(text)
        issues.append(LintIssue("needs_na", (match.start(), match.end())))
    return issues


def reverse_code(values: pd.Series, minimum: int = 1, maximum: int = 5) -> pd.Series:
    if minimum >= maximum:
        raise ValueError("minimum must be below maximum")
    numeric = pd.to_numeric(values, errors="coerce")
    return (minimum + maximum) - numeric


@dataclass(frozen=True)
class Reliability:
    alpha: float
    complete_n: int
    item_total: dict[str, float]
    alpha_if_deleted: dict[str, float]
    warnings: tuple[str, ...]


def cronbach_alpha(frame: pd.DataFrame) -> Reliability:
    numeric = frame.apply(pd.to_numeric, errors="coerce").dropna(axis=0, how="any")
    k = numeric.shape[1]
    if k < 2 or numeric.shape[0] < 2:
        raise ValueError("at least two items and two complete responses are required")
    total_variance = float(numeric.sum(axis=1).var(ddof=1))
    if total_variance == 0:
        raise ValueError("total score has zero variance")
    alpha = k / (k - 1) * (1 - float(numeric.var(ddof=1).sum()) / total_variance)
    item_total: dict[str, float] = {}
    deleted: dict[str, float] = {}
    for column in numeric:
        rest = numeric.drop(columns=[column])
        item_total[column] = float(numeric[column].corr(rest.sum(axis=1))) if rest.shape[1] else float("nan")
        if rest.shape[1] >= 2 and rest.sum(axis=1).var(ddof=1) > 0:
            deleted[column] = (rest.shape[1] / (rest.shape[1] - 1)) * (
                1 - float(rest.var(ddof=1).sum()) / float(rest.sum(axis=1).var(ddof=1))
            )
        else:
            deleted[column] = float("nan")
    warnings = []
    if k < 3:
        warnings.append("few_items")
    if len(numeric) < 10:
        warnings.append("few_complete_responses")
    if alpha > 0.95:
        warnings.append("possible_redundancy")
    if any(value < 0.3 for value in item_total.values()):
        warnings.append("check_reverse_coding_or_item_fit")
    return Reliability(alpha, len(numeric), item_total, deleted, tuple(warnings))


def export_markdown(
    items: list[dict[str, object]], anchors: list[str], anchors_vi: list[str] | None = None
) -> str:
    body = ["# Questionnaire", "", "Response options: " + " | ".join(anchors)]
    if anchors_vi:
        body.append("Response options (Vietnamese): " + " | ".join(anchors_vi))
    body.extend("" for _ in [0])
    body.extend(f"{index}. {markdown_escape(item.get('text', ''))}" for index, item in enumerate(items, 1))
    return "\n".join(body)


def export_csv(items: list[dict[str, object]], scale: str, points: int) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["n", "item", "reverse", "scale"])
    for index, item in enumerate(items, 1):
        text = csv_safe(str(item.get("text", "")))
        writer.writerow([index, text, bool(item.get("reverse", False)), csv_safe(f"{scale}_{points}")])
    return output.getvalue()
