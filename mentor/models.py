"""JSON-safe project models shared by the app's stages."""

from __future__ import annotations

import math
import re
import uuid
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Literal

from mentor.stages import STAGE_IDS

SCHEMA_VERSION = 2
GUIDE_QUESTION_MAX_CHARS = 500

# The loader's safety ceilings are the same maximums accepted by MethodsConfig.
METHODS_HARD_LIMITS = {
    "max_transcripts": 30,
    "max_transcript_chars": 200_000,
    "max_codes": 200,
    "max_themes": 50,
    "max_memos": 300,
    "max_journal_entries": 300,
    "note_chars": 2000,
    "max_guide_items": 40,
    "max_codebook_bytes": 1_000_000,
    "max_coding_rows": 20_000,
    "id_chars": 32,
    "name_chars": 80,
    "transcript_name_chars": 120,
    "guide_item_chars": GUIDE_QUESTION_MAX_CHARS,
    "segment_rows": 20_000,
}

STAGES_HARD_LIMITS = {
    "context_chars": 1000,
    "gap_angles_max_tokens": 2000,
    "rq_suggest_max_tokens": 2000,
    "cache_entries": 500,
    "max_concepts": 10,
    "max_synonyms": 15,
    "term_chars": 120,
    "slot_chars": 1000,
    "statement_chars": 2000,
    "max_gap_notes": 100,
    "note_chars": 4000,
    "max_sub_questions": 10,
    "max_ideas": 30,
    "question_chars": 600,
    "max_sources": 200,
    "cell_chars": 2000,
    "max_themes": 30,
    "theme_min_sources": 20,
    "max_criteria": 30,
    "criterion_chars": 600,
    "max_search_log": 60,
    "query_chars": 4000,
    "max_prisma_reasons": 30,
    "max_sections": 30,
    "max_claims": 40,
    "claim_chars": 1000,
    "max_figures": 20,
    "max_word_limit": 200000,
    "long_sentence_words": 100,
    "section_text_chars": 60000,
    "max_log_entries": 400,
    "log_note_chars": 1000,
    "max_revision_log": 200,
    "change_chars": 1000,
    "max_review_comments": 150,
    "review_text_chars": 5000,
    "abstract_chars": 6000,
    "abstract_word_limit": 1000,
    "title_chars": 600,
    "max_keywords": 10,
    "max_journals": 50,
    "cover_field_chars": 2000,
    "max_authors": 50,
    "declaration_note_chars": 1000,
    "max_issues_shown": 200,
}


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
    qual_approach_id: str = ""
    interview_guide: dict[str, object] = field(default_factory=dict)
    transcripts: list[dict[str, object]] = field(default_factory=list)
    codebook: list[dict[str, object]] = field(default_factory=list)
    codings: list[dict[str, object]] = field(default_factory=list)
    memos: list[dict[str, object]] = field(default_factory=list)
    themes: list[dict[str, object]] = field(default_factory=list)
    journal: list[dict[str, object]] = field(default_factory=list)
    trust: dict[str, bool] = field(default_factory=dict)
    agreement: dict[str, object] = field(default_factory=dict)
    mixed_design_id: str = ""
    joint_display: list[dict[str, str]] = field(default_factory=list)
    planner_ticks: dict[str, bool] = field(default_factory=dict)


@dataclass
class Project:
    name: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    save_transcripts: bool = False
    details: ProjectDetails = field(default_factory=ProjectDetails)
    current_stage_id: str = "topic_gap"
    stage_progress: dict[str, int] = field(default_factory=dict)
    messages: list[Message] = field(default_factory=list)
    memory_summary: str = ""
    memory_updated_at: str | None = None
    references: list[ReferenceTemplate] = field(default_factory=list)
    methods: MethodsPlan = field(default_factory=MethodsPlan)
    stage_work: dict[str, dict] = field(default_factory=dict)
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
            "id": self.id,
            "save_transcripts": self.save_transcripts,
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
            "methods": deepcopy(asdict(self.methods)),
            "stage_work": deepcopy(self.stage_work),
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
            if (
                isinstance(version, bool)
                or not isinstance(version, int)
                or version not in {1, SCHEMA_VERSION}
            ):
                raise ValueError(f"unsupported schema_version: {data.get('schema_version')!r}")
            project_id = data.get("id", uuid.uuid4().hex) if version == 1 else data.get("id")
            if not isinstance(project_id, str) or not re.fullmatch(r"[0-9a-f]{32}", project_id):
                raise ValueError("id must be 32 lowercase hexadecimal characters")
            save_transcripts = data.get("save_transcripts", False)
            if not isinstance(save_transcripts, bool):
                raise ValueError("save_transcripts must be a boolean")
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
            from mentor.stages_work.model import clean_stage_work

            stage_work = clean_stage_work(data.get("stage_work", {}), STAGES_HARD_LIMITS)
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
                id=project_id,
                save_transcripts=save_transcripts,
                details=details,
                current_stage_id=current_stage,
                stage_progress=progress,
                messages=messages,
                memory_summary=_optional_string(data, "memory_summary"),
                memory_updated_at=_nullable_iso(data.get("memory_updated_at"), "memory_updated_at"),
                references=references,
                methods=methods,
                stage_work=stage_work,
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
                    (key == "effect" or key == "statistic" and item.get("test_id") == "fisher_exact")
                    and val is None
                    and item.get("effect_note") == "infinite"
                    or isinstance(val, (int, float))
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
    limits = METHODS_HARD_LIMITS

    def text_value(item, key, cap):
        raw = item.get(key, "") if isinstance(item, dict) else ""
        return raw[:cap] if isinstance(raw, str) else ""

    qual_id = value.get("qual_approach_id", "")
    qual_id = (
        qual_id
        if isinstance(qual_id, str)
        and qual_id
        in {
            "reflexive_ta",
            "grounded_theory",
            "ipa",
            "case_study",
            "narrative",
            "content_analysis",
            "ethnography",
        }
        else ""
    )
    mixed_id = value.get("mixed_design_id", "")
    mixed_id = (
        mixed_id
        if isinstance(mixed_id, str)
        and mixed_id in {"convergent", "explanatory_sequential", "exploratory_sequential", "embedded"}
        else ""
    )
    guide = value.get("interview_guide", {})
    if not isinstance(guide, dict):
        guide = {}
    if not guide:
        guide_result = {}
    else:
        guide_result = None
    kind = guide.get("kind", "interview")
    kind = kind if isinstance(kind, str) and kind in {"interview", "focus_group"} else "interview"
    purpose = guide.get("purpose", "experiences")
    purpose = purpose if isinstance(purpose, str) and len(purpose) <= 80 else "experiences"
    raw_guide_items = guide.get("items", [])
    guide_items = (
        [
            {"section": x["section"], "text": text_value(x, "text", limits["guide_item_chars"])}
            for x in raw_guide_items[: limits["max_guide_items"]]
            if isinstance(x, dict)
            and isinstance(x.get("section"), str)
            and x.get("section") in {"opening", "main", "probe", "closing"}
            and isinstance(x.get("text"), str)
        ]
        if isinstance(raw_guide_items, list)
        else []
    )
    from mentor.methods.qual import segment, unique_name

    transcripts = []
    transcript_ids_seen = set()
    transcript_id_map = {}
    raw_transcripts = value.get("transcripts", [])
    if isinstance(raw_transcripts, list):
        for x in raw_transcripts[: limits["max_transcripts"]]:
            if not isinstance(x, dict) or not isinstance(x.get("id"), str) or not x["id"]:
                continue
            identity = x["id"][: limits["id_chars"]]
            if not identity or identity in transcript_ids_seen:
                continue
            transcript_ids_seen.add(identity)
            transcript_id_map[x["id"]] = identity
            text = text_value(x, "text", limits["max_transcript_chars"])
            transcript_row = {
                "id": identity,
                "name": unique_name(
                    text_value(x, "name", limits["transcript_name_chars"]),
                    [item["name"] for item in transcripts],
                ),
                "text": text,
                **(
                    {
                        "segment_count": (
                            max(0, min(limits["segment_rows"], x.get("segment_count", 0)))
                            if x.get("text_omitted") is True
                            and isinstance(x.get("segment_count"), int)
                            and not isinstance(x.get("segment_count"), bool)
                            else 0
                        ),
                        "text_omitted": True,
                    }
                    if x.get("text_omitted") is True
                    else {}
                ),
                "segment_mode": x.get("segment_mode")
                if isinstance(x.get("segment_mode"), str)
                and x.get("segment_mode") in {"paragraph", "speaker"}
                else "paragraph",
                "checked": x.get("checked") is True,
            }
            transcripts.append(transcript_row)
    codebook = []
    code_ids = set()
    code_names = set()
    code_ids_seen = set()
    code_id_map = {}
    raw_codes = value.get("codebook", [])
    if isinstance(raw_codes, list):
        for x in raw_codes[: limits["max_codes"]]:
            if not isinstance(x, dict) or not isinstance(x.get("id"), str) or not x["id"]:
                continue
            identity = x["id"][: limits["id_chars"]]
            name = text_value(x, "name", limits["name_chars"]).strip()
            if not identity or identity in code_ids_seen or not name:
                continue
            name = unique_name(name, code_names, limits["name_chars"])
            code_names.add(name.casefold())
            code_ids_seen.add(identity)
            code_id_map[x["id"]] = identity
            code_ids.add(identity)
            codebook.append(
                {
                    "id": identity,
                    "name": name,
                    **{
                        k: text_value(x, k, limits["note_chars"])
                        for k in ("definition", "include", "exclude", "example")
                    },
                }
            )
    codings = []
    raw_codings = value.get("codings", [])
    if isinstance(raw_codings, list):
        segment_counts = {
            item["id"]: (
                item.get("segment_count", 0)
                if item.get("text_omitted") is True
                else len(segment(item["text"], item["segment_mode"]).segments)
            )
            for item in transcripts
        }
        merged_codings = {}
        for x in raw_codings[: limits["max_coding_rows"]]:
            if (
                isinstance(x, dict)
                and isinstance(x.get("transcript_id"), str)
                and x.get("transcript_id") in transcript_id_map
                and isinstance(x.get("segment"), int)
                and not isinstance(x.get("segment"), bool)
                and x["segment"] >= 0
                and isinstance(x.get("code_ids"), list)
                and x["segment"] < segment_counts.get(transcript_id_map[x["transcript_id"]], 0)
            ):
                key = (transcript_id_map[x["transcript_id"]], x["segment"])
                merged_codings.setdefault(key, set()).update(
                    code_id_map[c] for c in x["code_ids"] if isinstance(c, str) and c in code_id_map
                )
        codings = [
            {"transcript_id": tid, "segment": index, "code_ids": sorted(ids)}
            for (tid, index), ids in merged_codings.items()
            if ids
        ]
    memos = []
    memo_ids_seen = set()
    raw_memos = value.get("memos", [])
    if isinstance(raw_memos, list):
        for x in raw_memos[: limits["max_memos"]]:
            if isinstance(x, dict) and isinstance(x.get("id"), str):
                identity = x["id"][: limits["id_chars"]]
                if not identity or identity in memo_ids_seen:
                    continue
                memo_ids_seen.add(identity)
                memos.append(
                    {
                        "id": identity,
                        "ts": text_value(x, "ts", 40),
                        "text": text_value(x, "text", limits["note_chars"]),
                        "code_id": code_id_map.get(x.get("code_id"), "")
                        if isinstance(x.get("code_id"), str)
                        else "",
                        "transcript_id": transcript_id_map.get(x.get("transcript_id"), "")
                        if isinstance(x.get("transcript_id"), str)
                        else "",
                    }
                )
    themes = []
    theme_ids_seen = set()
    raw_themes = value.get("themes", [])
    if isinstance(raw_themes, list):
        for x in raw_themes[: limits["max_themes"]]:
            if isinstance(x, dict) and isinstance(x.get("id"), str):
                identity = x["id"][: limits["id_chars"]]
                if not identity or identity in theme_ids_seen:
                    continue
                theme_ids_seen.add(identity)
                themes.append(
                    {
                        "id": identity,
                        "name": unique_name(
                            text_value(x, "name", limits["name_chars"]),
                            [theme["name"] for theme in themes],
                            limits["name_chars"],
                        ),
                        "definition": text_value(x, "definition", limits["note_chars"]),
                        "code_ids": [
                            code_id_map[c]
                            for c in x.get("code_ids", [])
                            if isinstance(c, str) and c in code_id_map
                        ][: limits["max_codes"]]
                        if isinstance(x.get("code_ids"), list)
                        else [],
                    }
                )
    journal = []
    raw_journal = value.get("journal", [])
    if isinstance(raw_journal, list):
        for x in raw_journal[: limits["max_journal_entries"]]:
            if (
                isinstance(x, dict)
                and isinstance(x.get("date"), str)
                and re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["date"])
            ):
                journal.append({"date": x["date"], "text": text_value(x, "text", 2000)})
    trust = value.get("trust", {})
    if isinstance(trust, dict):
        trust = {k: True for k, v in trust.items() if isinstance(k, str) and v is True}
        # Earlier builds stored criterion_id. Fold those keys into the shared
        # strategy identity so duplicate cards load the same saved choice.
        for criterion in ("credibility", "transferability", "dependability", "confirmability"):
            prefix = criterion + "_"
            for old_key in [key for key in trust if key.startswith(prefix)]:
                strategy_id = old_key[len(prefix) :]
                trust[strategy_id] = trust.pop(old_key)
    else:
        trust = {}
    agreement = value.get("agreement", {})

    def safe_number(item, field):
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            try:
                value_number = float(item)
            except (OverflowError, ValueError):
                return None
            if not math.isfinite(value_number):
                return None
            if field == "n":
                return int(item) if value_number.is_integer() and 0 <= value_number <= 600_000_000 else None
            if field == "percent":
                return item if 0 <= value_number <= 1 else None
            if field == "kappa":
                return item if -1 <= value_number <= 1 else None
        return None

    if isinstance(agreement, dict):
        cleaned_agreement = {}
        for field in ("n", "percent", "kappa"):
            if field in agreement and (number := safe_number(agreement[field], field)) is not None:
                cleaned_agreement[field] = number
        per_code_raw = agreement.get("per_code")
        if isinstance(per_code_raw, dict):
            per_code = {}
            for code_id, fields in list(per_code_raw.items())[: limits["max_codes"]]:
                if not isinstance(code_id, str) or not isinstance(fields, dict):
                    continue
                values = {
                    field: number
                    for field in ("percent", "kappa")
                    if (number := safe_number(fields.get(field), field)) is not None
                }
                if values:
                    per_code[code_id[: limits["id_chars"]]] = values
            if per_code:
                cleaned_agreement["per_code"] = per_code
        agreement = cleaned_agreement
    else:
        agreement = {}
    joint = []
    raw_joint = value.get("joint_display", [])
    if isinstance(raw_joint, list):
        for x in raw_joint[:30]:
            if isinstance(x, dict):
                joint.append({k: text_value(x, k, 2000) for k in ("topic", "quant", "qual", "inference")})
    ticks = value.get("planner_ticks", {})
    ticks = (
        {k: v for k, v in ticks.items() if isinstance(k, str) and isinstance(v, bool)}
        if isinstance(ticks, dict)
        else {}
    )
    return MethodsPlan(
        approach,
        dict(answers),
        design_id,
        test_id,
        power,
        results,
        {
            "scale_id": scale_id,
            "points": points,
            "na": na,
            "items": clean_items,
            **(
                {"alpha": float(survey["alpha"])}
                if isinstance(survey.get("alpha"), (int, float))
                and not isinstance(survey.get("alpha"), bool)
                and math.isfinite(float(survey["alpha"]))
                else {}
            ),
        }
        if survey
        else {},
        qual_id,
        guide_result
        if guide_result is not None
        else {"kind": kind, "purpose": purpose, "items": guide_items},
        transcripts,
        codebook,
        codings,
        memos,
        themes,
        journal,
        trust,
        agreement,
        mixed_id,
        joint,
        ticks,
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
