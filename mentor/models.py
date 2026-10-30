"""JSON-safe project models shared by the app's stages."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Literal

from mentor.stages import STAGE_IDS

SCHEMA_VERSION = 1


def stage_progress_counts(progress: dict[str, int], current_stage_id: str) -> dict[str, int]:
    """Count completed, active, and untouched stages for the dashboard."""
    counts = {"done": 0, "in_progress": 0, "not_started": 0}
    for stage_id in STAGE_IDS:
        value = progress.get(stage_id, 0)
        if value == 100:
            counts["done"] += 1
        elif value > 0 or stage_id == current_stage_id:
            counts["in_progress"] += 1
        else:
            counts["not_started"] += 1
    return counts


LEVELS = {"undergraduate": "Undergraduate", "masters": "Master's", "phd": "PhD"}


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class ProjectDetails:
    field: str = ""
    topic: str = ""
    level: str = ""
    target_journal: str = ""
    deadline: date | None = None

    def is_complete(self) -> bool:
        """Tell whether the minimum field, topic, and level are present."""
        return bool(self.field.strip() and self.topic.strip() and self.level)


@dataclass
class Message:
    role: Literal["user", "assistant", "notice"]
    content: str
    stage_id: str
    created_at: str = field(default_factory=_now)


@dataclass
class ReferenceTemplate:
    title: str
    url: str
    license: str
    source: str
    structure_summary: str
    doi: str = ""
    year: int | None = None
    venue: str = ""


@dataclass
class MethodsPlan:
    approach: str = ""
    chooser_answers: dict[str, str] = field(default_factory=dict)
    design_id: str = ""
    test_id: str = ""
    power: list[dict[str, object]] = field(default_factory=list)
    results: list[dict[str, object]] = field(default_factory=list)
    survey: dict[str, object] = field(default_factory=dict)


@dataclass
class Project:
    name: str
    details: ProjectDetails = field(default_factory=ProjectDetails)
    current_stage_id: str = "topic_gap"
    stage_progress: dict[str, int] = field(default_factory=dict)
    messages: list[Message] = field(default_factory=list)
    memory_summary: str = ""
    memory_updated_at: str | None = None
    references: list[ReferenceTemplate] = field(default_factory=list)
    methods: MethodsPlan = field(default_factory=MethodsPlan)
    spelling_dictionary: list[str] = field(default_factory=list)
    requests_since_reset: int = 0
    context_start_index: int = 0
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    @classmethod
    def new(cls, name: str) -> Project:
        """Create an empty project with progress initialized for all stages."""
        return cls(name=name, stage_progress={stage_id: 0 for stage_id in STAGE_IDS})

    def overall_progress(self) -> int:
        """Return the rounded mean of all eight stage progress values."""
        mean = sum(self.stage_progress.get(stage_id, 0) for stage_id in STAGE_IDS) / len(STAGE_IDS)
        return int(mean + 0.5)

    def to_dict(self) -> dict[str, object]:
        """Convert nested dataclasses and dates into JSON-serializable values."""
        return {
            "schema_version": SCHEMA_VERSION,
            "name": self.name,
            "details": {
                **asdict(self.details),
                "deadline": self.details.deadline.isoformat() if self.details.deadline else None,
            },
            "current_stage_id": self.current_stage_id,
            "stage_progress": dict(self.stage_progress),
            "messages": [asdict(message) for message in self.messages],
            "memory_summary": self.memory_summary,
            "memory_updated_at": self.memory_updated_at,
            "references": [asdict(reference) for reference in self.references],
            "methods": asdict(self.methods),
            "spelling_dictionary": list(self.spelling_dictionary),
            "requests_since_reset": self.requests_since_reset,
            "context_start_index": self.context_start_index,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> Project:
        """Validate persisted project data and rebuild its dataclasses."""
        try:
            if not isinstance(data, dict):
                raise ValueError("project data must be an object")
            version = data.get("schema_version")
            if isinstance(version, bool) or not isinstance(version, int) or version != SCHEMA_VERSION:
                raise ValueError(f"unsupported schema_version: {data.get('schema_version')!r}")
            name = _string(data, "name")
            details_data = data.get("details", {})
            if not isinstance(details_data, dict):
                raise ValueError("details must be an object")
            deadline_value = details_data.get("deadline")
            deadline = date.fromisoformat(deadline_value) if isinstance(deadline_value, str) else None
            if deadline_value is not None and deadline is None:
                raise ValueError("details.deadline must be an ISO date or null")
            details = ProjectDetails(
                field=_optional_string(details_data, "field"),
                topic=_optional_string(details_data, "topic"),
                level=_optional_string(details_data, "level"),
                target_journal=_optional_string(details_data, "target_journal"),
                deadline=deadline,
            )
            if details.level and details.level not in LEVELS:
                raise ValueError(f"unknown academic level: {details.level}")
            current_stage = _string(data, "current_stage_id")
            if current_stage not in STAGE_IDS:
                raise ValueError(f"unknown stage id: {current_stage}")
            raw_progress = data.get("stage_progress", {})
            if not isinstance(raw_progress, dict):
                raise ValueError("stage_progress must be an object")
            progress = {stage_id: 0 for stage_id in STAGE_IDS}
            for stage_id, value in raw_progress.items():
                if stage_id not in STAGE_IDS:
                    raise ValueError(f"unknown stage id in progress: {stage_id}")
                if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
                    raise ValueError(f"progress for {stage_id} must be an integer from 0 to 100")
                progress[stage_id] = value
            raw_messages = data.get("messages", [])
            if not isinstance(raw_messages, list):
                raise ValueError("messages must be a list")
            messages = []
            for item in raw_messages:
                if not isinstance(item, dict):
                    raise ValueError("each message must be an object")
                role = item.get("role")
                if role not in {"user", "assistant", "notice"}:
                    raise ValueError(f"invalid message role: {role!r}")
                stage_id = _string(item, "stage_id")
                if stage_id not in STAGE_IDS:
                    raise ValueError(f"unknown stage id in message: {stage_id}")
                messages.append(
                    Message(role, _string(item, "content"), stage_id, _iso_string(item, "created_at"))
                )
            raw_references = data.get("references", [])
            if not isinstance(raw_references, list) or len(raw_references) > 3:
                raise ValueError("references must be a list of at most 3 items")
            references = []
            for item in raw_references:
                if not isinstance(item, dict):
                    raise ValueError("each reference must be an object")
                year = item.get("year")
                if year is not None and (isinstance(year, bool) or not isinstance(year, int)):
                    raise ValueError("reference year must be an integer or null")
                references.append(
                    ReferenceTemplate(
                        *(
                            _string(item, key)
                            for key in ("title", "url", "license", "source", "structure_summary")
                        ),
                        _optional_string(item, "doi"),
                        year,
                        _optional_string(item, "venue"),
                    )
                )
            raw_methods = data.get("methods", {})
            methods = _methods_plan(raw_methods)
            spelling_dictionary = data.get("spelling_dictionary", [])
            if (
                not isinstance(spelling_dictionary, list)
                or len(spelling_dictionary) > 500
                or any(
                    not isinstance(word, str)
                    or not 1 <= len(word) <= 40
                    or not all(char.isalpha() or char in "'-" for char in word)
                    for word in spelling_dictionary
                )
            ):
                raise ValueError("spelling_dictionary must contain at most 500 valid words")
            spelling_dictionary = sorted(set(word.lower() for word in spelling_dictionary))
            requests = data.get("requests_since_reset", 0)
            if isinstance(requests, bool) or not isinstance(requests, int) or requests < 0:
                raise ValueError("requests_since_reset must be a non-negative integer")
            context_start = data.get("context_start_index", 0)
            if isinstance(context_start, bool) or not isinstance(context_start, int):
                raise ValueError("context_start_index must be an integer")
            if not 0 <= context_start <= len(messages):
                raise ValueError("context_start_index must be between 0 and the message count")
            return cls(
                name=name,
                details=details,
                current_stage_id=current_stage,
                stage_progress=progress,
                messages=messages,
                memory_summary=_optional_string(data, "memory_summary"),
                memory_updated_at=_nullable_iso(data.get("memory_updated_at"), "memory_updated_at"),
                references=references,
                methods=methods,
                spelling_dictionary=spelling_dictionary,
                requests_since_reset=requests,
                context_start_index=context_start,
                created_at=_iso_string(data, "created_at"),
                updated_at=_iso_string(data, "updated_at"),
            )
        except (KeyError, TypeError, OverflowError) as exc:
            raise ValueError(f"invalid project data: {exc}") from exc


def _methods_plan(value: object) -> MethodsPlan:
    """Load optional lab notes tolerantly so an old or partial plan never blocks a project."""
    if not isinstance(value, dict):
        return MethodsPlan()
    approach = value.get("approach", "")
    design_id = value.get("design_id", "")
    test_id = value.get("test_id", "")
    answers = value.get("chooser_answers", {})
    approach = (
        approach
        if isinstance(approach, str) and approach in {"", "quantitative", "qualitative", "mixed"}
        else ""
    )
    known_designs = {
        "descriptive_survey",
        "cross_sectional",
        "correlational",
        "randomised_experiment",
        "quasi_experimental",
        "single_group_pre_post",
        "longitudinal_panel",
        "secondary_data",
        "case_study",
        "interview_study",
        "grounded_theory",
        "phenomenology",
        "ethnography",
        "convergent_mixed",
        "explanatory_sequential",
        "exploratory_sequential",
    }
    known_tests = {
        "one_sample_t",
        "independent_t",
        "paired_t",
        "mann_whitney",
        "wilcoxon",
        "one_way_anova",
        "welch_anova",
        "tukey_hsd",
        "games_howell",
        "kruskal_wallis",
        "dunn_holm",
        "chi_square_independence",
        "chi_square_goodness",
        "fisher_exact",
        "mcnemar",
        "pearson",
        "spearman",
        "simple_linear_regression",
        "multiple_linear_regression",
        "binary_logistic_regression",
    }
    design_id = design_id if isinstance(design_id, str) and design_id in known_designs else ""
    test_id = test_id if isinstance(test_id, str) and test_id in known_tests else ""
    if not isinstance(answers, dict):
        answers = {}
    answer_values = {
        "aim": {"describe", "compare", "relate", "predict", "experiences", "process_case"},
        "data": {"numbers", "words", "both"},
        "time": {"weeks", "months", "year_plus"},
        "access": {"small", "large", "existing_data"},
        "intervene": {"yes", "no"},
    }
    answers = {
        k: v
        for k, v in answers.items()
        if k in answer_values and isinstance(v, str) and v in answer_values[k]
    }
    power = value.get("power", [])
    results = value.get("results", [])
    survey = value.get("survey", {})
    if not isinstance(power, list):
        power = []
    if not isinstance(results, list):
        results = []
    if not isinstance(survey, dict):
        survey = {}

    def valid_entry(item: object, allowed: set[str]) -> bool:
        numeric_fields = {
            "n_per_group",
            "n_total",
            "n_complete",
            "invitations",
            "n",
            "statistic",
            "p",
            "effect",
            "d",
            "d_z",
            "ratio",
            "p1",
            "p2",
            "r",
            "f",
            "groups",
            "confidence",
            "margin",
            "proportion",
            "population",
            "response_rate",
            "alpha",
            "power",
            "tails",
        }
        return (
            isinstance(item, dict)
            and set(item) <= allowed
            and all(
                isinstance(key, str)
                and (
                    (
                        key == "effect"
                        or key == "statistic" and item.get("test_id") == "fisher_exact"
                    )
                    and val is None
                    and item.get("effect_note") == "infinite"
                    or
                    isinstance(val, (int, float))
                    and not isinstance(val, bool)
                    and math.isfinite(float(val))
                    or isinstance(val, str)
                    and len(val) <= 80
                    and key not in numeric_fields
                )
                for key, val in item.items()
            )
        )

    power_keys = {
        "kind",
        "n_per_group",
        "n_total",
        "n_complete",
        "d",
        "d_z",
        "ratio",
        "p1",
        "p2",
        "r",
        "f",
        "groups",
        "confidence",
        "margin",
        "proportion",
        "population",
        "response_rate",
        "invitations",
        "alpha",
        "power",
        "tails",
    }
    result_keys = {"test_id", "n", "statistic", "df", "p", "effect", "effect_note"}
    power_kinds = {
        "independent_means",
        "paired_means",
        "two_proportions",
        "correlation",
        "one_way_anova",
        "survey_proportion",
    }
    power = [item for item in power if valid_entry(item, power_keys) and item.get("kind") in power_kinds][
        -10:
    ]
    results = [
        item for item in results if valid_entry(item, result_keys) and item.get("test_id") in known_tests
    ][-20:]
    scale_id = survey.get("scale_id", "")
    points = survey.get("points", 5)
    na = survey.get("na", True)
    items = survey.get("items", [])
    if not isinstance(scale_id, str) or scale_id not in {
        "agreement",
        "frequency",
        "importance",
        "satisfaction",
        "likelihood",
    }:
        scale_id = ""
    if isinstance(points, bool) or not isinstance(points, int) or points not in {5, 7}:
        points = 5
    if not isinstance(na, bool):
        na = True
    if not isinstance(items, list):
        items = []
    clean_items = [
        {"text": item["text"], "reverse": item["reverse"]}
        for item in items[:60]
        if isinstance(item, dict)
        and set(item) == {"text", "reverse"}
        and isinstance(item["text"], str)
        and len(item["text"]) <= 500
        and isinstance(item["reverse"], bool)
    ]
    return MethodsPlan(
        approach,
        dict(answers),
        design_id,
        test_id,
        power,
        results,
        {"scale_id": scale_id, "points": points, "na": na, "items": clean_items} if survey else {},
    )


def _string(data: dict[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    return value


def _optional_string(data: dict[str, object], key: str) -> str:
    value = data.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    return value


def _iso_string(data: dict[str, object], key: str) -> str:
    value = _string(data, key)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{key} must be an ISO-8601 datetime") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise ValueError(f"{key} must use UTC")
    return value


def _nullable_iso(value: object, key: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{key} must be an ISO-8601 datetime or null")
    return _iso_string({key: value}, key)
