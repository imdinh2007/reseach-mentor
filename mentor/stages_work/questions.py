"""Local research-question templates, checks, and hypothesis builder."""

from __future__ import annotations

import re
from dataclasses import dataclass
from string import Formatter

from mentor.stages_work.topic import _has_term, _words


@dataclass(frozen=True)
class Issue:
    kind: str
    message_key: str
    hint_key: str


_YES_NO = re.compile(
    r"^(is|are|was|were|do|does|did|can|could|will|would|should|has|have|had|may|might)\b", re.I
)
_VAGUE = (
    "impact",
    "effect",
    "effects",
    "effective",
    "effectiveness",
    "affect",
    "influence",
    "success",
    "better",
    "improve",
    "tác động",
    "ảnh hưởng",
    "hiệu quả",
    "tốt hơn",
    "cải thiện",
)
_MEASURE = (
    "score",
    "scores",
    "rate",
    "rates",
    "level",
    "levels",
    "frequency",
    "accuracy",
    "performance",
    "achievement",
    "satisfaction",
    "attitude",
    "attitudes",
    "intention",
    "intentions",
    "retention",
    "cost",
    "costs",
    "time",
    "use",
    "adherence",
    "anxiety",
    "wellbeing",
    "engagement",
    "engagements",
    "grade",
    "grades",
    "điểm",
    "tỷ lệ",
    "mức độ",
    "tần suất",
    "sự hài lòng",
    "thái độ",
)


def _singular(word: str) -> str:
    """Normalize a simple English plural form for measure matching."""
    if not word.isascii() or not word.isalpha():
        return word
    if word.endswith("ies") and len(word) > 3:
        return word[:-3] + "y"
    if word.endswith(("ses", "xes", "ches", "shes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def question_check_slots(framework: str | None, slots: dict | None) -> dict[str, str]:
    """Project saved fields to the active framework's group and outcome slots."""
    source = slots if isinstance(slots, dict) else {}
    group_field, outcome_field = {
        "spider": ("sample", "evaluation"),
        "pico": ("population", "outcome"),
        "peo": ("population", "outcome"),
        "pcc": ("population", "concept"),
    }.get(framework, ("population", "outcome"))
    result = {group_field: source.get(group_field, "")}
    result["outcome"] = source.get(outcome_field, "")
    return result


def check_question(text: str, slots: dict | None = None) -> list[Issue]:
    """Return concise local issues for a research question."""
    value = " ".join(text.split())
    if not value:
        return []
    low = value.casefold()
    words = _words(value)
    issues = []
    if (
        _YES_NO.match(value)
        or (low.startswith("liệu") and low.endswith("không?"))
        or ("có " in low and low.endswith("không?"))
    ):
        issues.append(Issue("yes_no", "rq.yes_no", "rq.yes_no_hint"))
    wh = r"(?:what|which|who|where|when|why|how|gì|ai|ở đâu|khi nào|tại sao|thế nào|như thế nào)"
    two_wh = re.search(rf"{wh}\b.+\b(and)\s+{wh}\b", low) or re.search(
        r"\b(?:gì|ai|ở đâu|khi nào|tại sao|thế nào|như thế nào)\b.+\bvà\b"
        r"(?:\s+[^\W_]+){0,4}\s+(?:gì|ai|ở đâu|khi nào|tại sao|thế nào|như thế nào)\b",
        low,
    )
    if value.count("?") > 1 or two_wh:
        issues.append(Issue("double", "rq.double", "rq.double_hint"))
    population = (slots or {}).get("population") or (slots or {}).get("sample", "")
    population = population.strip() if isinstance(population, str) else ""
    if population:
        cues = [w for w in _words(population) if len(w) >= 3]
        has_population = bool(cues and any(_has_term(value, cue) for cue in cues))
    else:
        has_population = bool(re.search(r"\b(among|in|for|at|within|of|between|trong|ở|tại|của|giữa)\b", low))
    if not has_population:
        issues.append(Issue("no_population", "rq.population", "rq.population_hint"))
    measure_terms = {
        " ".join(_singular(word) for word in term.split()) if term.isascii() else term
        for term in _MEASURE
    }
    question_measures = {_singular(word) for word in words}
    if any(_has_term(value, term) for term in _VAGUE) and not any(
        term in question_measures for term in measure_terms if " " not in term
    ) and not any(_has_term(value, term) for term in measure_terms if " " in term):
        outcome = (slots or {}).get("outcome", "")
        outcome = outcome.strip() if isinstance(outcome, str) else ""
        if not outcome or not any(_has_term(value, word) for word in _words(outcome)):
            issues.append(Issue("vague_outcome", "rq.vague", "rq.vague_hint"))
    if re.search(r"\b(should|ought)\b|\bnên\b", low):
        issues.append(Issue("value_laden", "rq.value", "rq.value_hint"))
    if len(words) > 30:
        issues.append(Issue("too_long", "rq.long", "rq.long_hint"))
    return issues


def build_candidates(question_type: str, framework: str, slots: dict[str, str]) -> list[str]:
    """Build up to four non-yes/no candidates from filled framework slots."""
    if question_type not in {
        "descriptive",
        "comparative",
        "relational",
        "causal_effect",
        "experience",
        "process",
        "evaluation",
    } or framework not in {"pico", "peo", "spider", "pcc"}:
        return []

    def full(value: str) -> str:
        return " ".join(value.split())

    from mentor.stages_work.content import load_rq_templates

    template_row = next(
        (
            row
            for row in load_rq_templates()
            if row["type"] == question_type and row["framework"] == framework
        ),
        None,
    )
    if template_row is None:
        return []
    values = {key: full(value.strip()) for key, value in slots.items() if isinstance(value, str)}
    values["population"] = full((slots.get("population") or slots.get("sample", "")).strip())
    values["sample"] = full((slots.get("sample") or slots.get("population", "")).strip())
    topic_source = (
        (slots.get("phenomenon") or slots.get("concept", ""))
        if question_type in {"experience", "process"}
        else (slots.get("outcome") or slots.get("phenomenon") or slots.get("concept", ""))
    )
    values["outcome"] = full(topic_source.strip())
    values["phenomenon"] = full((slots.get("phenomenon") or slots.get("concept", "")).strip())
    values["concept"] = full((slots.get("concept") or slots.get("phenomenon", "")).strip())
    period = full(slots.get("time", "").strip())
    values["time_phrase"] = f" over {period}" if period else ""
    candidates = []
    for template in template_row["templates"]:
        required = {
            field for _, field, _, _ in Formatter().parse(template) if field and field != "time_phrase"
        }
        if any(not values.get(field) for field in required):
            continue
        candidate = template.format(**values)
        candidates.append(candidate)
    return candidates[:4]


def build_hypotheses(
    kind: str, group: str, comparison: str, outcome: str, population: str, direction: str
) -> tuple[str, str]:
    """Build editable English H1 and H0 statements from student inputs."""
    if kind == "relational":
        relation = {"positive": "positive", "negative": "negative"}.get(direction, "")
        h1 = (
            f"H1: There is a {relation + ' ' if relation else ''}relationship between "
            f"{group} and {outcome} among {population}."
        )
        h0 = f"H0: There is no relationship between {group} and {outcome} among {population}."
    elif kind == "causal_effect":
        verb = "increase" if direction == "higher" else "decrease" if direction == "lower" else "affect"
        h1 = f"H1: {group} will {verb} {outcome} compared with {comparison} among {population}."
        h0 = f"H0: {group} will have no effect on {outcome} compared with {comparison} among {population}."
    else:
        if direction in {"higher", "lower"}:
            h1 = (
                f"H1: {population} in the {group} group will have {direction} {outcome} "
                f"than those in the {comparison} group."
            )
        else:
            h1 = (
                f"H1: {population} in the {group} group will differ in {outcome} "
                f"from those in the {comparison} group."
            )
        h0 = (
            f"H0: There is no difference in {outcome} between {population} in the {group} group "
            f"and those in the {comparison} group."
        )
    h1 = h1[:4] + h1[4:5].upper() + h1[5:] if len(h1) > 4 else h1
    h0 = h0[:4] + h0[4:5].upper() + h0[5:] if len(h0) > 4 else h0
    return h1, h0
