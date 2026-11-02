from pathlib import Path

import pytest

from mentor.config import (
    DEFAULT_CONFIG_PATH,
    ConfigError,
    MissingAPIKeyError,
    api_key_env_for,
    get_api_key,
    has_api_key,
    load_config,
    load_system_prompt,
)


def write_config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults_load_from_project_config() -> None:
    cfg = load_config()
    assert cfg == load_config(DEFAULT_CONFIG_PATH)
    assert cfg.llm.model == "deepseek-flash"
    assert cfg.llm.timeout_seconds == 60
    assert cfg.scholar.timeout_seconds == 20
    assert cfg.llm.provider == "deepseek"
    assert cfg.anthropic.model == "claude-haiku-5-5"
    assert cfg.anthropic.max_output_tokens == 16000
    assert cfg.assistant.max_paragraph_chars == 3000
    assert cfg.assistant.check_max_tokens == 1200
    assert cfg.assistant.live_check_seconds == 20
    assert cfg.assistant.live_max_tokens == 800
    assert cfg.assistant.live_batch_sentences == 20
    assert cfg.assistant.live_batch_chars == 3000
    assert cfg.assistant.live_cache_entries == 300
    assert cfg.assistant.live_max_marks == 40
    assert cfg.upload.max_bytes == 10_000_000
    assert cfg.gym.grade_max_tokens == 400
    assert cfg.gym.daily_mix_size == 10
    assert cfg.stages.context_chars == 600
    assert cfg.stages.max_sources == 60 and cfg.stages.max_sections == 15
    assert cfg.stages.cell_chars == 500 and cfg.stages.max_themes == 12
    assert cfg.stages.max_criteria == 10 and cfg.stages.query_chars == 1000
    assert cfg.stages.max_prisma_reasons == 10 and cfg.stages.max_word_limit == 50_000
    assert cfg.stages.gap_angles_max_tokens == 400
    assert cfg.stages.rq_suggest_max_tokens == 500


@pytest.mark.parametrize(
    "setting",
    [
        "cache_entries=501",
        "max_concepts=11",
        "max_sources=201",
        "cell_chars=2001",
        "max_themes=31",
        "theme_min_sources=21",
        "max_criteria=31",
        "criterion_chars=601",
        "max_search_log=61",
        "query_chars=4001",
        "max_prisma_reasons=31",
        "max_sections=31",
        "max_claims=41",
        "claim_chars=1001",
        "max_figures=21",
        "max_word_limit=200001",
        "section_text_chars=60001",
        "abstract_chars=6001",
        "max_issues_shown=201",
        "unknown_setting=1",
    ],
)
def test_stages_config_rejects_hard_limit_and_unknown_keys(tmp_path: Path, setting: str) -> None:
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, f"[stages]\n{setting}"))


def test_new_stage_limits_have_spec_defaults() -> None:
    cfg = load_config()
    assert cfg.stages.long_sentence_words == 35
    assert cfg.stages.section_text_chars == 20000
    assert cfg.stages.abstract_chars == 3000
    assert cfg.stages.max_issues_shown == 30


@pytest.mark.parametrize(
    "setting",
    [
        "pass_score=0",
        "pass_score=101",
        "cache_entries=0",
        "near_copy_ratio=1.1",
        "topic_field_chars=0",
        "unknown_setting=1",
    ],
)
def test_gym_config_rejects_invalid_values(tmp_path: Path, setting: str) -> None:
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, f"[gym]\n{setting}"))


def test_scholar_defaults_and_custom_values(tmp_path: Path) -> None:
    cfg = load_config(write_config(tmp_path, "[scholar]\nmax_results=5\ncache_entries=8\n"))
    assert cfg.scholar.per_source_limit == 10
    assert cfg.scholar.recent_years == 5
    assert cfg.scholar.max_results == 5
    assert cfg.scholar.cache_entries == 8
    assert cfg.scholar.fulltext_max_bytes == 15_000_000
    assert cfg.scholar.fulltext_max_pages == 60
    assert cfg.scholar.openalex_key_env == "OPENALEX_API_KEY"
    assert cfg.scholar.core_key_env == "CORE_API_KEY"
    assert cfg.scholar.semantic_scholar_key_env == "SEMANTIC_SCHOLAR_API_KEY"


@pytest.mark.parametrize(
    "value",
    [
        "max_results=0",
        "max_results=51",
        "cache_entries=0",
        "fulltext_max_bytes=99999",
        "fulltext_max_pages=0",
        'openalex_key_env="sk-secret-value"',
        'api_key="sk-secret-value"',
    ],
)
def test_scholar_config_rejects_invalid_limits_and_secrets(tmp_path: Path, value: str) -> None:
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, f"[scholar]\n{value}"))


def test_provider_and_anthropic_validation(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="provider"):
        load_config(write_config(tmp_path, '[llm]\nprovider="other"'))
    for setting in ['effort="urgent"', "max_output_tokens=15999", 'api_key="secret"']:
        with pytest.raises(ConfigError):
            load_config(write_config(tmp_path, f"[anthropic]\n{setting}"))
    with pytest.raises(ConfigError, match="ANTHROPIC_API_KEY"):
        load_config(write_config(tmp_path, '[anthropic]\napi_key="secret"'))


@pytest.mark.parametrize(
    "text, match", [("[other]\nx=1", "unknown section"), ("[llm]\nextra=1", "unknown key")]
)
def test_rejects_unknown_config_items(tmp_path: Path, text: str, match: str) -> None:
    with pytest.raises(ConfigError, match=match):
        load_config(write_config(tmp_path, text))


def test_rejects_api_key_in_config(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="API keys must not be stored"):
        load_config(write_config(tmp_path, '[llm]\napi_key="secret"'))


@pytest.mark.parametrize(
    "misplaced_key",
    ['api_key="secret"', '[memory]\napi_key="secret"', '[llm.nested]\napi_key="secret"'],
)
def test_api_key_error_uses_configured_environment_variable(tmp_path: Path, misplaced_key: str) -> None:
    path = write_config(tmp_path, f'[llm]\napi_key_env="PAPER_KEY"\n{misplaced_key}')
    with pytest.raises(ConfigError, match="PAPER_KEY"):
        load_config(path)


def test_invalid_utf8_is_a_config_error(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_bytes(b"[llm]\nmodel=\xff")
    with pytest.raises(ConfigError, match="Invalid config.*config.toml.*utf-8"):
        load_config(path)


@pytest.mark.parametrize(
    "text",
    [
        "[llm]\ntemperature=3",
        "[llm]\nmax_retries=-1",
        "[context]\nrecent_messages=true",
        "[assistant]\ncheck_max_tokens=199",
        "[assistant]\nlive_check_seconds=4",
        "[assistant]\nlive_check_seconds=true",
        "[assistant]\nlive_max_tokens=199",
        "[assistant]\nlive_max_tokens=true",
        "[assistant]\nlive_batch_chars=199",
        "[assistant]\nlive_batch_chars=true",
        "[assistant]\nlive_batch_sentences=0",
        "[assistant]\nlive_batch_sentences=true",
        "[assistant]\nlive_cache_entries=0",
        "[assistant]\nlive_cache_entries=true",
        "[assistant]\nlive_max_marks=0",
        "[assistant]\nlive_max_marks=true",
        "[assistant]\ntemperature=2.1",
        "[upload]\nfeedback_part_chars=499",
        "[upload]\nmax_pdf_pages=0",
        '[llm]\nmodel=""',
    ],
)
def test_rejects_bad_values(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, text))


def test_http_allowed_only_for_localhost(tmp_path: Path) -> None:
    local = load_config(write_config(tmp_path, '[llm]\nbase_url="http://localhost:8080/v1"'))
    assert local.llm.base_url == "http://localhost:8080/v1"
    with pytest.raises(ConfigError, match="https"):
        load_config(write_config(tmp_path, '[llm]\nbase_url="http://example.com"'))


@pytest.mark.parametrize(
    "url", ["https://[oops", "https:///missing", "https://example.com:bad", "https://example.com:99999"]
)
def test_rejects_malformed_url_hosts_and_ports(tmp_path: Path, url: str) -> None:
    escaped = url.replace('"', '\\"')
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, f'[llm]\nbase_url="{escaped}"'))


def test_relative_project_path_is_based_on_config_directory(tmp_path: Path) -> None:
    cfg = load_config(write_config(tmp_path, '[storage]\nprojects_dir="my-projects"'))
    assert cfg.storage.projects_dir == tmp_path / "my-projects"


@pytest.mark.parametrize(
    "setting",
    [
        'backend="cloud"',
        "max_projects=0",
        "max_project_bytes=-1",
        "max_import_bytes=0",
        "max_practice_attempts=true",
        'database_url_env=""',
    ],
)
def test_storage_settings_reject_invalid_values(tmp_path: Path, setting: str) -> None:
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, "[storage]\n" + setting))


def test_missing_file_and_bad_toml(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="file not found"):
        load_config(tmp_path / "absent.toml")
    with pytest.raises(ConfigError, match="Invalid config"):
        load_config(write_config(tmp_path, "[llm\n"))


def test_key_presence_and_safe_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_config()
    monkeypatch.delenv(cfg.llm.api_key_env, raising=False)
    assert not has_api_key(cfg)
    with pytest.raises(MissingAPIKeyError) as missing:
        get_api_key(cfg)
    assert cfg.llm.api_key_env in str(missing.value)
    monkeypatch.setenv(cfg.llm.api_key_env, "  ")
    assert not has_api_key(cfg)
    with pytest.raises(MissingAPIKeyError):
        get_api_key(cfg)
    monkeypatch.setenv(cfg.llm.api_key_env, "secret-value")
    assert has_api_key(cfg)
    assert get_api_key(cfg) == "secret-value"
    assert api_key_env_for(cfg, "deepseek") == "DEEPSEEK_API_KEY"
    assert api_key_env_for(cfg, "anthropic") == "ANTHROPIC_API_KEY"
    monkeypatch.delenv(cfg.llm.api_key_env)
    assert "secret-value" not in str(missing.value)


def test_load_system_prompt(tmp_path: Path) -> None:
    cfg = load_config(write_config(tmp_path, ""))
    (tmp_path / "system_prompt.txt").write_text("Guide students carefully.", encoding="utf-8")
    assert load_system_prompt(cfg) == "Guide students carefully."
    (tmp_path / "system_prompt.txt").write_text("  ", encoding="utf-8")
    with pytest.raises(ConfigError, match="blank"):
        load_system_prompt(cfg)


def test_pricing_config_defaults_and_validation(tmp_path: Path) -> None:
    cfg = load_config(write_config(tmp_path, ""))
    assert cfg.pricing.checked == "2026-11-02"
    assert [item.model for item in cfg.pricing.models] == ["deepseek-flash", "claude-haiku-5-5"]
    good = load_config(
        write_config(
            tmp_path,
            '[pricing]\nchecked="2026-01-31"\n'
            'models=[{model="m", input_usd_per_mtok=0, output_usd_per_mtok=2}]',
        )
    )
    assert good.pricing.models[0].output_usd_per_mtok == 2
    invalid = [
        "[pricing]\nextra=1",
        '[pricing]\nchecked="2026-02-30"',
        '[pricing]\nmodels=[{model="m", input_usd_per_mtok=-1, output_usd_per_mtok=2}]',
        '[pricing]\nmodels=[{model="m", input_usd_per_mtok=1, output_usd_per_mtok=2}, '
        '{model="m", input_usd_per_mtok=1, output_usd_per_mtok=2}]',
    ]
    for text in invalid:
        with pytest.raises(ConfigError):
            load_config(write_config(tmp_path, text))
