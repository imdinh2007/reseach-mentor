"""Application configuration and the isolated API-key access point."""

from __future__ import annotations

import io
import math
import os
import re
import tempfile
import threading
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from dotenv.parser import parse_stream

from mentor.i18n import translate
from mentor.models import METHODS_HARD_LIMITS, STAGES_HARD_LIMITS

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT / "config.toml"
PROVIDERS = ("deepseek", "anthropic")
_ENV_FILE_LOCK = threading.Lock()
_CREDENTIAL_REVISION = 0


class ConfigError(Exception):
    """Raised when configuration or its required local resources are invalid."""

    def __init__(self, message: str, message_key: str | None = None, params: dict[str, str] | None = None):
        self.message_key = message_key
        self.params = params or {}
        super().__init__(message)


class MissingAPIKeyError(ConfigError):
    """Raised when the configured API-key environment variable is unavailable."""

    def __init__(self, env_name: str):
        params = {"env_name": env_name}
        super().__init__(
            f"Set the {env_name} environment variable to enable chat", "error.key_missing", params
        )


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "deepseek"
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    api_key_env: str = "DEEPSEEK_API_KEY"
    timeout_seconds: int = 60
    max_retries: int = 3
    temperature: float = 0.4
    max_output_tokens: int = 2048


@dataclass(frozen=True)
class AnthropicConfig:
    model: str = "claude-haiku-5-5"
    api_key_env: str = "ANTHROPIC_API_KEY"
    timeout_seconds: int = 120
    max_retries: int = 3
    effort: str = "low"
    max_output_tokens: int = 16000


@dataclass(frozen=True)
class MemoryConfig:
    reset_every_requests: int = 15
    summary_max_words: int = 300


@dataclass(frozen=True)
class ContextConfig:
    recent_messages: int = 10
    max_upload_chars: int = 40000
    reference_summary_max_chars: int = 1500


@dataclass(frozen=True)
class StorageConfig:
    projects_dir: Path = Path("projects")
    backend: str = "file"
    database_url_env: str = "DATABASE_URL"
    max_projects: int = 30
    max_project_bytes: int = 8_000_000
    max_import_bytes: int = 8_000_000
    max_practice_attempts: int = 5000


@dataclass(frozen=True)
class DeployConfig:
    mode: str = "local"
    rate_limit_per_minute: int = 20
    default_key_policy: str = "student"
    default_monthly_token_quota: int = 200000
    access_recheck_seconds: int = 30
    session_touch_seconds: int = 60


@dataclass(frozen=True)
class ModelPrice:
    model: str
    input_usd_per_mtok: float
    output_usd_per_mtok: float


@dataclass(frozen=True)
class PricingConfig:
    checked: str = "2026-11-02"
    models: tuple[ModelPrice, ...] = (
        ModelPrice("deepseek-flash", 0.30, 1.20),
        ModelPrice("claude-haiku-5-5", 0.10, 0.50),
    )


@dataclass(frozen=True)
class ScholarConfig:
    per_source_limit: int = 10
    recent_years: int = 5
    contact_email: str = ""
    timeout_seconds: int = 20
    max_results: int = 15
    cache_entries: int = 20
    fulltext_max_bytes: int = 15_000_000
    fulltext_max_pages: int = 60
    openalex_key_env: str = "OPENALEX_API_KEY"
    core_key_env: str = "CORE_API_KEY"
    semantic_scholar_key_env: str = "SEMANTIC_SCHOLAR_API_KEY"


@dataclass(frozen=True)
class AssistantConfig:
    max_paragraph_chars: int = 3000
    check_max_tokens: int = 1200
    max_suggestions: int = 12
    cache_entries: int = 50
    temperature: float = 0.0
    live_check_seconds: int = 20
    live_max_tokens: int = 800
    live_batch_sentences: int = 20
    live_batch_chars: int = 3000
    live_cache_entries: int = 300
    live_max_marks: int = 40


@dataclass(frozen=True)
class UploadConfig:
    max_bytes: int = 10_000_000
    max_pdf_pages: int = 80
    max_docx_unzipped_bytes: int = 60_000_000
    feedback_part_chars: int = 6000


@dataclass(frozen=True)
class GymConfig:
    pass_score: int = 80
    grade_max_tokens: int = 400
    topic_max_tokens: int = 1200
    topic_sentences: int = 10
    max_paraphrase_chars: int = 600
    near_copy_ratio: float = 0.9
    max_issues: int = 5
    example_after_tries: int = 3
    cache_entries: int = 50
    daily_mix_size: int = 10
    new_cards_per_day: int = 10
    topic_field_chars: int = 200


@dataclass(frozen=True)
class MethodsConfig:
    max_upload_bytes: int = 10_000_000
    max_xlsx_unzipped_bytes: int = 60_000_000
    max_rows: int = 50_000
    max_columns: int = 100
    alpha: float = 0.05
    shapiro_max_n: int = 5_000
    review_max_tokens: int = 600
    review_max_items: int = 30
    review_item_chars: int = 300
    cache_entries: int = 50
    context_chars: int = 300
    max_survey_items: int = 60
    max_transcripts: int = 30
    max_transcript_chars: int = 200_000
    max_codes: int = 200
    max_themes: int = 50
    max_memos: int = 300
    max_journal_entries: int = 300
    note_chars: int = 2000
    max_guide_items: int = 40
    max_codebook_bytes: int = 1_000_000
    max_coding_rows: int = 20_000


@dataclass(frozen=True)
class StagesConfig:
    context_chars: int = 600
    gap_angles_max_tokens: int = 400
    rq_suggest_max_tokens: int = 500
    cache_entries: int = 50
    max_concepts: int = 6
    max_synonyms: int = 8
    term_chars: int = 60
    slot_chars: int = 300
    statement_chars: int = 600
    max_gap_notes: int = 30
    note_chars: int = 1000
    max_sub_questions: int = 5
    max_ideas: int = 10
    question_chars: int = 300
    max_sources: int = 60
    cell_chars: int = 500
    max_themes: int = 12
    theme_min_sources: int = 2
    max_criteria: int = 10
    criterion_chars: int = 200
    max_search_log: int = 20
    query_chars: int = 1000
    max_prisma_reasons: int = 10
    max_sections: int = 15
    max_claims: int = 12
    claim_chars: int = 300
    max_figures: int = 5
    max_word_limit: int = 50000
    long_sentence_words: int = 35
    section_text_chars: int = 20000
    max_log_entries: int = 120
    log_note_chars: int = 200
    max_revision_log: int = 60
    change_chars: int = 300
    max_review_comments: int = 40
    review_text_chars: int = 1500
    abstract_chars: int = 3000
    abstract_word_limit: int = 250
    title_chars: int = 300
    max_keywords: int = 6
    max_journals: int = 15
    cover_field_chars: int = 600
    max_authors: int = 15
    declaration_note_chars: int = 300
    max_issues_shown: int = 30


@dataclass(frozen=True)
class AppConfig:
    llm: LLMConfig
    anthropic: AnthropicConfig
    memory: MemoryConfig
    context: ContextConfig
    storage: StorageConfig
    scholar: ScholarConfig
    assistant: AssistantConfig
    upload: UploadConfig
    gym: GymConfig
    methods: MethodsConfig
    stages: StagesConfig
    root: Path
    deploy: DeployConfig = field(default_factory=DeployConfig)
    pricing: PricingConfig = field(default_factory=PricingConfig)


_DEFAULTS = {
    "llm": LLMConfig,
    "anthropic": AnthropicConfig,
    "memory": MemoryConfig,
    "context": ContextConfig,
    "storage": StorageConfig,
    "scholar": ScholarConfig,
    "assistant": AssistantConfig,
    "upload": UploadConfig,
    "gym": GymConfig,
    "methods": MethodsConfig,
    "stages": StagesConfig,
    "deploy": DeployConfig,
    "pricing": PricingConfig,
}
_KEYS = {
    "llm": {
        "provider",
        "base_url",
        "model",
        "api_key_env",
        "timeout_seconds",
        "max_retries",
        "temperature",
        "max_output_tokens",
    },
    "anthropic": {"model", "api_key_env", "timeout_seconds", "max_retries", "effort", "max_output_tokens"},
    "memory": {"reset_every_requests", "summary_max_words"},
    "context": {"recent_messages", "max_upload_chars", "reference_summary_max_chars"},
    "storage": set(StorageConfig.__dataclass_fields__),
    "scholar": {
        "per_source_limit",
        "recent_years",
        "contact_email",
        "timeout_seconds",
        "max_results",
        "cache_entries",
        "fulltext_max_bytes",
        "fulltext_max_pages",
        "openalex_key_env",
        "core_key_env",
        "semantic_scholar_key_env",
    },
    "assistant": {
        "max_paragraph_chars",
        "check_max_tokens",
        "max_suggestions",
        "cache_entries",
        "temperature",
        "live_check_seconds",
        "live_max_tokens",
        "live_batch_sentences",
        "live_batch_chars",
        "live_cache_entries",
        "live_max_marks",
    },
    "upload": {"max_bytes", "max_pdf_pages", "max_docx_unzipped_bytes", "feedback_part_chars"},
    "gym": {
        "pass_score",
        "grade_max_tokens",
        "topic_max_tokens",
        "topic_sentences",
        "max_paraphrase_chars",
        "near_copy_ratio",
        "max_issues",
        "example_after_tries",
        "cache_entries",
        "daily_mix_size",
        "new_cards_per_day",
        "topic_field_chars",
    },
    "methods": set(MethodsConfig.__dataclass_fields__),
    "stages": set(StagesConfig.__dataclass_fields__),
    "deploy": set(DeployConfig.__dataclass_fields__),
    "pricing": {"checked", "models"},
}


def _config_error(path: Path, reason: str) -> ConfigError:
    return ConfigError(f"Invalid config {path}: {reason}")


def _validate_values(data: dict[str, object], path: Path) -> None:
    llm_values = data.get("llm", {})
    anthropic_values = data.get("anthropic", {})
    llm_env = (
        llm_values.get("api_key_env", "DEEPSEEK_API_KEY")
        if isinstance(llm_values, dict)
        else "DEEPSEEK_API_KEY"
    )
    anthropic_env = (
        anthropic_values.get("api_key_env", "ANTHROPIC_API_KEY")
        if isinstance(anthropic_values, dict)
        else "ANTHROPIC_API_KEY"
    )

    def reject_secret_key(section: str, values: dict[str, object]) -> None:
        for key, value in values.items():
            if key == "api_key":
                raise _config_error(
                    path,
                    "API keys must not be stored in config.toml; "
                    f"set the {api_key_env_for_section(section, values, llm_env, anthropic_env)} "
                    "environment variable instead",
                )
            if isinstance(value, dict):
                reject_secret_key(f"{section}.{key}", value)

    for section, values in data.items():
        if not isinstance(values, dict):
            raise _config_error(path, f"section [{section}] must contain keys")
        reject_secret_key(section, values)


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    """Load and validate TOML settings, filling omitted values from defaults."""
    config_path = Path(path).expanduser().resolve()
    try:
        with config_path.open("rb") as config_file:
            data = tomllib.load(config_file)
    except FileNotFoundError as exc:
        raise _config_error(config_path, "file not found") from exc
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as exc:
        raise _config_error(config_path, str(exc)) from exc

    _validate_values(data, config_path)
    unknown_sections = set(data) - set(_KEYS)
    if unknown_sections:
        section = sorted(unknown_sections)[0]
        raise _config_error(config_path, f"unknown section [{section}]")

    configs: dict[str, object] = {}
    for section, cls in _DEFAULTS.items():
        values = data.get(section, {})
        unknown_keys = set(values) - _KEYS[section]
        if unknown_keys:
            raise _config_error(config_path, f"unknown key [{section}].{sorted(unknown_keys)[0]}")
        defaults = cls()
        if section == "pricing":
            checked = values.get("checked", defaults.checked)
            models = values.get(
                "models",
                [
                    {
                        "model": item.model,
                        "input_usd_per_mtok": item.input_usd_per_mtok,
                        "output_usd_per_mtok": item.output_usd_per_mtok,
                    }
                    for item in defaults.models
                ],
            )
            try:
                from datetime import date

                if (
                    not isinstance(checked, str)
                    or len(checked) != 10
                    or date.fromisoformat(checked).isoformat() != checked
                ):
                    raise ValueError
            except ValueError as exc:
                raise _config_error(config_path, "[pricing].checked must be a YYYY-MM-DD date") from exc
            if not isinstance(models, list) or len(models) > 30:
                raise _config_error(config_path, "[pricing].models must contain at most 30 entries")
            prices, names = [], set()
            for item in models:
                if not isinstance(item, dict) or set(item) != {
                    "model",
                    "input_usd_per_mtok",
                    "output_usd_per_mtok",
                }:
                    raise _config_error(
                        config_path, "each [pricing].models entry needs exactly model and two prices"
                    )
                name = item["model"]
                if not isinstance(name, str) or not name.strip() or name in names:
                    raise _config_error(config_path, "[pricing].models names must be non-empty and unique")
                names.add(name)
                pair = (item["input_usd_per_mtok"], item["output_usd_per_mtok"])
                if any(
                    isinstance(price, bool)
                    or not isinstance(price, (int, float))
                    or not math.isfinite(price)
                    or price < 0
                    for price in pair
                ):
                    raise _config_error(config_path, "[pricing] prices must be finite numbers at least zero")
                prices.append(ModelPrice(name, float(pair[0]), float(pair[1])))
            configs[section] = PricingConfig(checked, tuple(prices))
            continue
        parsed: dict[str, object] = {}
        for key, default in defaults.__dict__.items():
            value = values.get(key, default)
            if key == "projects_dir":
                if isinstance(value, Path):
                    value = str(value)
                if not isinstance(value, str) or not value.strip():
                    raise _config_error(config_path, "[storage].projects_dir must be a non-empty string")
                target = Path(value).expanduser()
                parsed[key] = (
                    (config_path.parent / target).resolve() if not target.is_absolute() else target.resolve()
                )
            elif key in {
                "base_url",
                "model",
                "api_key_env",
                "contact_email",
                "provider",
                "effort",
                "openalex_key_env",
                "core_key_env",
                "semantic_scholar_key_env",
                "database_url_env",
                "mode",
                "default_key_policy",
            }:
                if not isinstance(value, str):
                    raise _config_error(config_path, f"[{section}].{key} must be a string")
                if key in {"base_url", "model", "api_key_env", "provider", "effort"} and not value.strip():
                    raise _config_error(config_path, f"[{section}].{key} must not be empty")
                if (key == "api_key_env" or key.endswith("_key_env")) and not re.fullmatch(
                    r"[A-Za-z_][A-Za-z0-9_]*", value
                ):
                    raise _config_error(config_path, f"[{section}].{key} must be a non-empty identifier")
                if key == "provider" and value not in PROVIDERS:
                    raise _config_error(config_path, f"[llm].provider must be one of {', '.join(PROVIDERS)}")
                if key == "database_url_env" and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
                    raise _config_error(
                        config_path, "[storage].database_url_env must be a non-empty identifier"
                    )
                if (
                    section == "anthropic"
                    and key == "effort"
                    and value not in {"low", "medium", "high", "xhigh", "max"}
                ):
                    raise _config_error(
                        config_path, "[anthropic].effort must be low, medium, high, xhigh, or max"
                    )
                parsed[key] = value
            elif section == "storage" and key == "backend":
                if not isinstance(value, str) or value not in {"file", "sql"}:
                    raise _config_error(config_path, "[storage].backend must be file or sql")
                parsed[key] = value
            elif key in {"temperature", "near_copy_ratio", "alpha"}:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise _config_error(config_path, f"[{section}].temperature must be a number")
                maximum = 1 if key == "near_copy_ratio" else 2
                valid = (0 < value < 0.5) if key == "alpha" else (0 <= value <= maximum)
                if not valid:
                    if key == "near_copy_ratio":
                        raise _config_error(config_path, "[gym].near_copy_ratio must be between 0 and 1")
                    if key == "alpha":
                        raise _config_error(config_path, "[methods].alpha must be between 0 and 0.5")
                    raise _config_error(config_path, f"[{section}].temperature must be between 0 and 2")
                parsed[key] = float(value)
            else:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise _config_error(config_path, f"[{section}].{key} must be an integer")
                minimum = 0 if key == "max_retries" else 1
                if section == "deploy" and key in {"default_monthly_token_quota", "access_recheck_seconds"}:
                    minimum = 0
                if section == "assistant" and key == "check_max_tokens":
                    minimum = 200
                if section == "assistant" and key == "live_check_seconds":
                    minimum = 5
                if section == "assistant" and key == "live_max_tokens":
                    minimum = 200
                if section == "assistant" and key == "live_batch_chars":
                    minimum = 200
                if section == "upload" and key == "feedback_part_chars":
                    minimum = 500
                if section == "anthropic" and key == "max_output_tokens":
                    minimum = 16000
                if section == "gym" and key == "pass_score" and value > 100:
                    raise _config_error(config_path, "[gym].pass_score must be between 1 and 100")
                if section == "scholar" and key == "max_results":
                    minimum = 1
                    if value > 50:
                        raise _config_error(config_path, "[scholar].max_results must be at most 50")
                if section == "scholar" and key == "fulltext_max_bytes":
                    minimum = 100_000
                if section == "methods" and key in METHODS_HARD_LIMITS and value > METHODS_HARD_LIMITS[key]:
                    raise _config_error(
                        config_path,
                        f"[methods].{key} must be at most {METHODS_HARD_LIMITS[key]}",
                    )
                if section == "stages" and key in STAGES_HARD_LIMITS and value > STAGES_HARD_LIMITS[key]:
                    raise _config_error(
                        config_path,
                        f"[stages].{key} must be at most {STAGES_HARD_LIMITS[key]}",
                    )
                if value < minimum:
                    reason = (
                        " because Haiku 5.5 thinks by default and thinking counts toward max_tokens"
                        if key == "max_output_tokens" and section == "anthropic"
                        else ""
                    )
                    raise _config_error(config_path, f"[{section}].{key} must be at least {minimum}{reason}")
                parsed[key] = value
            if section == "deploy" and key == "mode":
                if not isinstance(value, str) or value not in {"local", "hosted"}:
                    raise _config_error(config_path, "[deploy].mode must be local or hosted")
                parsed[key] = value
            if section == "deploy" and key == "default_key_policy":
                if not isinstance(value, str) or value not in {"student", "owner"}:
                    raise _config_error(config_path, "[deploy].default_key_policy must be student or owner")
                parsed[key] = value
        configs[section] = cls(**parsed)

    llm = configs["llm"]
    anthropic = configs["anthropic"]
    try:
        parsed_url = urlsplit(llm.base_url)
        hostname = parsed_url.hostname
        _validated_port = parsed_url.port  # Accessing port validates syntax and range.
    except ValueError as exc:
        raise _config_error(config_path, f"[llm].base_url is invalid: {exc}") from exc
    if parsed_url.scheme != "https" and not (
        parsed_url.scheme == "http" and parsed_url.hostname in {"localhost", "127.0.0.1"}
    ):
        raise _config_error(
            config_path, "[llm].base_url must use https:// (http:// is allowed only for localhost)"
        )
    if not parsed_url.netloc or not hostname:
        raise _config_error(config_path, "[llm].base_url must include a hostname")

    return AppConfig(
        llm=llm,
        anthropic=anthropic,
        memory=configs["memory"],
        context=configs["context"],
        storage=configs["storage"],
        scholar=configs["scholar"],
        assistant=configs["assistant"],
        upload=configs["upload"],
        gym=configs["gym"],
        methods=configs["methods"],
        stages=configs["stages"],
        deploy=configs["deploy"],
        pricing=configs["pricing"],
        root=config_path.parent,
    )


def effective_config(cfg: AppConfig, secrets: dict | None = None) -> AppConfig:
    """Apply hosted deployment overrides without changing the source config."""
    from dataclasses import replace

    mode = cfg.deploy.mode
    if secrets is not None:
        section = secrets.get("deploy", {}) if isinstance(secrets, dict) else {}
        if isinstance(section, dict) and "mode" in section:
            mode = section["mode"]
    if not isinstance(mode, str) or mode not in {"local", "hosted"}:
        raise ConfigError("Invalid deploy mode; expected local or hosted")
    storage = replace(cfg.storage, backend="sql") if mode == "hosted" else cfg.storage
    return replace(cfg, deploy=replace(cfg.deploy, mode=mode), storage=storage)


def config_path_override() -> str | None:
    """Read the optional config path while keeping environment access in this module."""
    return os.environ.get("MENTOR_CONFIG")


def storage_database_url(env_name: str, secrets_url: str | None = None) -> str | None:
    """Read the hosted database secret without exposing it to UI or error text."""
    return secrets_url or os.environ.get(env_name)


def load_system_prompt(cfg: AppConfig) -> str:
    """Read the mentor instructions bundled beside the application config."""
    prompt_path = cfg.root / "system_prompt.txt"
    try:
        prompt = prompt_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Could not read system prompt {prompt_path}: {exc}") from exc
    if not prompt.strip():
        raise ConfigError(f"System prompt {prompt_path} is blank")
    return prompt


def load_env_file(cfg: AppConfig) -> None:
    """Load the project .env without replacing values already set by the shell."""
    if os.environ.get("MENTOR_SKIP_DOTENV") == "1":
        return
    with _ENV_FILE_LOCK:
        load_dotenv(cfg.root / ".env", override=False)


def credential_revision() -> int:
    """Return the version of credentials saved or forgotten in this process."""
    with _ENV_FILE_LOCK:
        revision = _CREDENTIAL_REVISION
    try:
        import streamlit as st

        return revision + int(st.session_state.get("_session_key_revision", 0))
    except Exception:
        return revision


def _is_env_binding(binding, env_name: str) -> bool:
    """Match dotenv names, including a BOM or quotes kept in the source text."""
    key = (binding.key or "").lstrip("\ufeff")
    if len(key) >= 2 and key[0] == key[-1] and key[0] in {"'", '"'}:
        key = key[1:-1]
    return key == env_name


def _kept_dotenv_text(text: str, env_name: str) -> str:
    """Drop env_name's bindings and keep every other byte of the file as it was."""
    # dotenv's parser silently drops a leading BOM, so set it aside and put it back.
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    kept: list[str] = [bom]
    for binding in parse_stream(io.StringIO(text[len(bom) :])):
        original = binding.original.string
        if _is_env_binding(binding, env_name):
            # A binding's text starts with the blank (or whitespace-only) lines before it; keep those lines.
            lead = original[: len(original) - len(original.lstrip())]
            kept.append(lead[: max(lead.rfind("\n"), lead.rfind("\r")) + 1])
        else:
            kept.append(original)
    return "".join(kept)


def api_key_env_for(cfg: AppConfig, provider: str) -> str:
    """Return the environment variable name for one supported provider."""
    if provider == "deepseek":
        return cfg.llm.api_key_env
    if provider == "anthropic":
        return cfg.anthropic.api_key_env
    raise ValueError(f"Unsupported LLM provider: {provider}")


def get_api_key(cfg: AppConfig, provider: str | None = None) -> str:
    """Return the configured key only to trusted caller code, never in errors."""
    provider = provider or cfg.llm.provider
    if cfg.deploy.mode == "hosted":
        from mentor.hosted.keys import resolve_key

        value = resolve_key(cfg, provider)
        if not value:
            raise MissingAPIKeyError(api_key_env_for(cfg, provider))
        return value
    env_name = api_key_env_for(cfg, provider)
    value = os.environ.get(env_name, "").strip()
    if not value:
        raise MissingAPIKeyError(env_name)
    return value


def has_api_key(cfg: AppConfig, provider: str | None = None) -> bool:
    """Check key availability without exposing its value."""
    if cfg.deploy.mode == "hosted":
        from mentor.hosted.keys import resolve_key

        return bool(resolve_key(cfg, provider or cfg.llm.provider))
    return bool(os.environ.get(api_key_env_for(cfg, provider or cfg.llm.provider), "").strip())


def scholar_keys(cfg: AppConfig) -> dict[str, str]:
    """Read optional scholarly API keys only when a student starts a search."""
    if cfg.deploy.mode == "hosted":
        from mentor.hosted.secrets import secret_section

        return {
            name: str(secret_section("scholar_keys").get(name, "")).strip()
            for name in ("openalex", "core", "semantic_scholar")
        }
    return {
        "openalex": os.environ.get(cfg.scholar.openalex_key_env, "").strip(),
        "core": os.environ.get(cfg.scholar.core_key_env, "").strip(),
        "semantic_scholar": os.environ.get(cfg.scholar.semantic_scholar_key_env, "").strip(),
    }


def save_api_key(cfg: AppConfig, provider: str, value: str) -> None:
    """Save one validated key locally and make it available to this process."""
    if cfg.deploy.mode == "hosted":
        raise ConfigError("Session keys are not saved in hosted mode")
    env_name = api_key_env_for(cfg, provider)
    value = value.strip()
    if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{8,512}", value):
        raise ConfigError(translate("en", "error.invalid_key"), "error.invalid_key")
    path = cfg.root / ".env"
    global _CREDENTIAL_REVISION
    with _ENV_FILE_LOCK:
        try:
            original = path.read_bytes().decode("utf-8") if path.exists() else ""
            kept = _kept_dotenv_text(original, env_name)
            if kept and not kept.endswith(("\n", "\r")):
                kept += "\n"
            kept += f"{env_name}={value}\n"
            _replace_env_file(path, kept.encode("utf-8"))
            os.environ[env_name] = value
            _CREDENTIAL_REVISION += 1
        except Exception as exc:
            raise ConfigError(
                f"Could not save the key to .env: {getattr(exc, 'strerror', None) or 'I/O error'}",
                "error.key_save",
            ) from None


def forget_api_key(cfg: AppConfig, provider: str) -> None:
    """Remove one provider key from the local file and this process."""
    if cfg.deploy.mode == "hosted":
        raise ConfigError("Session keys are not saved in hosted mode")
    env_name = api_key_env_for(cfg, provider)
    path = cfg.root / ".env"
    global _CREDENTIAL_REVISION
    with _ENV_FILE_LOCK:
        try:
            if path.exists():
                original = path.read_bytes().decode("utf-8")
                contents = _kept_dotenv_text(original, env_name)
                _replace_env_file(path, contents.encode("utf-8"))
            os.environ.pop(env_name, None)
            _CREDENTIAL_REVISION += 1
        except Exception as exc:
            raise ConfigError(
                f"Could not update .env: {getattr(exc, 'strerror', None) or 'I/O error'}",
                "error.key_forget",
            ) from None


def _replace_env_file(path: Path, contents: bytes) -> None:
    """Write an env file privately, then atomically replace the old file."""
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".env.")
    try:
        # mkstemp creates mode 0600; fchmod keeps that guarantee explicit on POSIX.
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        temp_file = os.fdopen(fd, "wb")
        fd = None
        with temp_file:
            temp_file.write(contents)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.replace(temp_name, path)
    except BaseException:
        try:
            if fd is not None:
                os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def api_key_env_for_section(
    section: str, values: dict[str, object], llm_env: object, anthropic_env: object
) -> str:
    """Pick the key hint for the section containing a misplaced secret."""
    default = anthropic_env if section.split(".", 1)[0] == "anthropic" else llm_env
    env_name = values.get("api_key_env", default)
    return env_name if isinstance(env_name, str) else str(default)
