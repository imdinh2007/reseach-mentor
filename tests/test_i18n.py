from __future__ import annotations

import ast
import re
import string
from pathlib import Path

import pytest

from mentor.i18n import STRINGS, translate


def test_translation_tables_match_and_placeholders_match() -> None:
    assert STRINGS["en"].keys() == STRINGS["vi"].keys()
    parser = string.Formatter()
    for key, english in STRINGS["en"].items():
        vietnamese = STRINGS["vi"][key]
        assert vietnamese.strip()
        en_fields = {name for _, name, _, _ in parser.parse(english) if name}
        vi_fields = {name for _, name, _, _ in parser.parse(vietnamese) if name}
        assert en_fields == vi_fields, key


def test_vietnamese_stage_and_card_titles_are_translated() -> None:
    assert STRINGS["vi"]["stage.topic_gap.title"] != STRINGS["en"]["stage.topic_gap.title"]
    assert STRINGS["vi"]["card.chat.title"] != STRINGS["en"]["card.chat.title"]


def test_translation_fallback_and_missing_key(monkeypatch) -> None:
    assert translate("unknown", "card.chat.title") == STRINGS["en"]["card.chat.title"]
    vietnamese = dict(STRINGS["vi"])
    del vietnamese["card.chat.title"]
    monkeypatch.setitem(STRINGS, "vi", vietnamese)
    assert translate("vi", "card.chat.title") == STRINGS["en"]["card.chat.title"]
    with pytest.raises(KeyError):
        translate("en", "missing.developer.key")


def test_literal_translation_keys_in_application_exist() -> None:
    root = Path(__file__).resolve().parents[1]
    paths = [root / "app.py", *root.glob("mentor/**/*.py")]
    pattern = re.compile(r'(?:\bt\(\s*["\']([^"\']+)["\']|\btranslate\(\s*[^,]+,\s*["\']([^"\']+)["\'])')
    for path in paths:
        for match in pattern.findall(path.read_text(encoding="utf-8")):
            key = next(value for value in match if value)
            assert key in STRINGS["en"], f"{path.relative_to(root)} references missing {key}"


def test_application_sources_parse_as_python_312() -> None:
    root = Path(__file__).resolve().parents[1]
    paths = [root / "app.py", *root.glob("mentor/**/*.py"), *root.glob("tests/**/*.py")]
    for path in paths:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 12))


def test_student_error_keys_exist() -> None:
    from mentor.config import MissingAPIKeyError
    from mentor.llm.client import (
        LLMAuthError,
        LLMBadRequestError,
        LLMConnectionError,
        LLMError,
        LLMRateLimitError,
        LLMRefusalError,
        LLMResponseError,
        LLMServerError,
        LLMTimeoutError,
    )

    errors = [
        LLMError("error.generic"),
        LLMAuthError("ENV"),
        LLMRateLimitError(),
        LLMTimeoutError(),
        LLMConnectionError(),
        LLMServerError(),
        LLMBadRequestError(),
        LLMResponseError(),
        LLMRefusalError(),
        MissingAPIKeyError("ENV"),
    ]
    assert all(error.message_key in STRINGS["en"] for error in errors)
    assert all(
        error.user_message == translate("en", error.message_key, **error.params)
        for error in errors
        if isinstance(error, LLMError)
    )
    assert all(set(error.params) <= {"env_name", "config_section"} for error in errors)


def test_api_key_config_errors_have_translation_keys(tmp_path, monkeypatch) -> None:
    import mentor.config as config
    from mentor.config import ConfigError, forget_api_key, load_config, save_api_key

    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    cfg = load_config(config_path)
    with pytest.raises(ConfigError) as invalid:
        save_api_key(cfg, "deepseek", "bad key")
    assert invalid.value.message_key in STRINGS["en"]

    def fail_replace(*args, **kwargs):
        raise OSError("permission denied")

    monkeypatch.setattr(config.os, "replace", fail_replace)
    with pytest.raises(ConfigError) as save_error:
        save_api_key(cfg, "deepseek", "valid-key-value")
    assert save_error.value.message_key in STRINGS["en"]

    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=value-key\n", encoding="utf-8")
    with pytest.raises(ConfigError) as forget_error:
        forget_api_key(cfg, "deepseek")
    assert forget_error.value.message_key in STRINGS["en"]


def test_i18n_has_no_adjacent_string_literals_without_boundary_space():
    import ast
    import io
    import tokenize
    from pathlib import Path

    source = Path(__file__).parents[1].joinpath("mentor/i18n.py").read_text(encoding="utf-8")
    ast.parse(source)
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    for left, right in zip(tokens, tokens[1:], strict=False):
        if left.type != tokenize.STRING or right.type != tokenize.STRING:
            continue
        left_text, right_text = ast.literal_eval(left.string), ast.literal_eval(right.string)
        if not left_text or not right_text:
            continue
        boundary = left_text[-1].isalpha() or left_text[-1] in ",;"
        assert not (boundary and right_text[0].isalpha()), (left.start, right.start, left_text, right_text)
