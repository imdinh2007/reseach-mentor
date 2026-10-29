"""Application configuration and the isolated API-key access point."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT / "config.toml"


class ConfigError(Exception):
    """Raised when configuration or its required local resources are invalid."""


class MissingAPIKeyError(ConfigError):
    """Raised when the configured API-key environment variable is unavailable."""


@dataclass(frozen=True)
class LLMConfig:
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    api_key_env: str = "DEEPSEEK_API_KEY"
    timeout_seconds: int = 60
    max_retries: int = 3
    temperature: float = 0.4
    max_output_tokens: int = 2048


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


@dataclass(frozen=True)
class ScholarConfig:
    per_source_limit: int = 10
    recent_years: int = 5
    contact_email: str = ""
    timeout_seconds: int = 20


@dataclass(frozen=True)
class AppConfig:
    llm: LLMConfig
    memory: MemoryConfig
    context: ContextConfig
    storage: StorageConfig
    scholar: ScholarConfig
    root: Path


_DEFAULTS = {
    "llm": LLMConfig,
    "memory": MemoryConfig,
    "context": ContextConfig,
    "storage": StorageConfig,
    "scholar": ScholarConfig,
}
_KEYS = {
    "llm": {
        "base_url",
        "model",
        "api_key_env",
        "timeout_seconds",
        "max_retries",
        "temperature",
        "max_output_tokens",
    },
    "memory": {"reset_every_requests", "summary_max_words"},
    "context": {"recent_messages", "max_upload_chars", "reference_summary_max_chars"},
    "storage": {"projects_dir"},
    "scholar": {"per_source_limit", "recent_years", "contact_email", "timeout_seconds"},
}


def _config_error(path: Path, reason: str) -> ConfigError:
    return ConfigError(f"Invalid config {path}: {reason}")


def _validate_values(data: dict[str, object], path: Path, api_key_env: str) -> None:
    def reject_secret_key(section: str, values: dict[str, object]) -> None:
        for key, value in values.items():
            if key == "api_key":
                raise _config_error(
                    path,
                    "API keys must not be stored in config.toml; "
                    f"set the {api_key_env} environment variable instead",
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

    configured_llm = data.get("llm", {})
    env_name = (
        configured_llm.get("api_key_env", "DEEPSEEK_API_KEY")
        if isinstance(configured_llm, dict)
        else "DEEPSEEK_API_KEY"
    )
    _validate_values(data, config_path, env_name)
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
            elif key in {"base_url", "model", "api_key_env", "contact_email"}:
                if not isinstance(value, str):
                    raise _config_error(config_path, f"[{section}].{key} must be a string")
                if key in {"base_url", "model", "api_key_env"} and not value.strip():
                    raise _config_error(config_path, f"[{section}].{key} must not be empty")
                if key == "api_key_env" and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
                    raise _config_error(config_path, "[llm].api_key_env must be a non-empty identifier")
                parsed[key] = value
            elif key == "temperature":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise _config_error(config_path, "[llm].temperature must be a number")
                if not 0 <= value <= 2:
                    raise _config_error(config_path, "[llm].temperature must be between 0 and 2")
                parsed[key] = float(value)
            else:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise _config_error(config_path, f"[{section}].{key} must be an integer")
                minimum = 0 if key == "max_retries" else 1
                if value < minimum:
                    raise _config_error(config_path, f"[{section}].{key} must be at least {minimum}")
                parsed[key] = value
        configs[section] = cls(**parsed)

    llm = configs["llm"]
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
        memory=configs["memory"],
        context=configs["context"],
        storage=configs["storage"],
        scholar=configs["scholar"],
        root=config_path.parent,
    )


def config_path_override() -> str | None:
    """Read the optional config path while keeping environment access in this module."""
    return os.environ.get("MENTOR_CONFIG")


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
    load_dotenv(cfg.root / ".env", override=False)


def get_api_key(cfg: AppConfig) -> str:
    """Return the configured key only to trusted caller code, never in errors."""
    value = os.environ.get(cfg.llm.api_key_env, "").strip()
    if not value:
        raise MissingAPIKeyError(f"Set the {cfg.llm.api_key_env} environment variable to enable chat")
    return value


def has_api_key(cfg: AppConfig) -> bool:
    """Check key availability without exposing its value."""
    return bool(os.environ.get(cfg.llm.api_key_env, "").strip())
