import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from mentor.config import ConfigError, forget_api_key, load_config, save_api_key


def config_at(root: Path):
    path = root / "config.toml"
    path.write_text("", encoding="utf-8")
    return load_config(path)


def test_save_creates_private_file_and_sets_process_key(tmp_path, monkeypatch):
    cfg = config_at(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    save_api_key(cfg, "anthropic", "sk-claude-123456")
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-claude-123456"
    assert "ANTHROPIC_API_KEY=sk-claude-123456" in (tmp_path / ".env").read_text()
    assert (tmp_path / ".env").stat().st_mode & 0o777 == 0o600


def test_save_replaces_value_and_preserves_other_lines(tmp_path, monkeypatch):
    cfg = config_at(tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text("OTHER=value\nDEEPSEEK_API_KEY=old-key-value\n", encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "old-key-value")
    save_api_key(cfg, "deepseek", "new-key-value")
    contents = env_file.read_text()
    assert "OTHER=value" in contents
    assert "DEEPSEEK_API_KEY=new-key-value" in contents
    assert "old-key-value" not in contents


def test_save_round_trips_all_allowed_key_characters(tmp_path):
    from dotenv import dotenv_values

    cfg = config_at(tmp_path)
    key = "AZaz09._~+/=-key_123"
    save_api_key(cfg, "deepseek", key)
    assert dotenv_values(tmp_path / ".env")["DEEPSEEK_API_KEY"] == key


def test_forget_removes_file_key_and_process_key(tmp_path, monkeypatch):
    cfg = config_at(tmp_path)
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=some-key-value\nOTHER=keep\n", encoding="utf-8")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "some-key-value")
    forget_api_key(cfg, "anthropic")
    assert "ANTHROPIC_API_KEY" not in (tmp_path / ".env").read_text()
    assert "OTHER=keep" in (tmp_path / ".env").read_text()
    assert "ANTHROPIC_API_KEY" not in os.environ


@pytest.mark.parametrize(
    "value", ["too", '"quoted-key-value"', "dollar$key-value", "hash#key-value", "back\\slash-key",
              "has spaces key", "newline\nkey", "nonascii-é-key"]
)
def test_invalid_key_is_rejected_without_echo(tmp_path, value):
    cfg = config_at(tmp_path)
    with pytest.raises(ConfigError) as error:
        save_api_key(cfg, "anthropic", value)
    assert value not in str(error.value)


def test_oserror_message_does_not_include_key(tmp_path, monkeypatch):
    import mentor.config as config

    cfg = config_at(tmp_path)
    key = "secret-api-key-value"

    def fail(*args, **kwargs):
        raise OSError(13, "Permission denied", str(tmp_path / ".env"))

    (tmp_path / ".env").write_text("OTHER=keep\n", encoding="utf-8")
    monkeypatch.setattr(config.os, "replace", fail)
    with pytest.raises(ConfigError, match="Permission denied") as error:
        save_api_key(cfg, "anthropic", key)
    assert key not in str(error.value)
    assert (tmp_path / ".env").read_text() == "OTHER=keep\n"
    assert list(tmp_path.glob(".env.*")) == []


def test_existing_env_permissions_and_other_lines_are_preserved(tmp_path):
    cfg = config_at(tmp_path)
    path = tmp_path / ".env"
    path.write_bytes(b"# keep comment\nexport OTHER=one\nANTHROPIC_API_KEY=old-value\n")
    path.chmod(0o644)
    save_api_key(cfg, "anthropic", "new-value-key")
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_bytes() == (
        b"# keep comment\nexport OTHER=one\nANTHROPIC_API_KEY=new-value-key\n"
    )


def test_concurrent_saves_keep_both_provider_keys(tmp_path, monkeypatch):
    cfg = config_at(tmp_path)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    values = [("deepseek", "deepseek-secret"), ("anthropic", "anthropic-secret")]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda item: save_api_key(cfg, *item), values * 4))
    contents = (tmp_path / ".env").read_text()
    assert "DEEPSEEK_API_KEY=deepseek-secret" in contents
    assert "ANTHROPIC_API_KEY=anthropic-secret" in contents


def test_save_and_forget_preserve_dotenv_bindings_and_multiline_values(tmp_path, monkeypatch):
    cfg = config_at(tmp_path)
    path = tmp_path / ".env"
    path.write_bytes(
        b"# keep this comment\n\n\"ANTHROPIC_API_KEY\"=old-one\n"
        b"'ANTHROPIC_API_KEY'=old-two\nexport ANTHROPIC_API_KEY=old-three\n"
        b"OTHER=\"first line\nANTHROPIC_API_KEY=inside-value\nlast line\"\n"
        b"\xef\xbb\xbfANTHROPIC_API_KEY=old-four\nEND=keep"
    )
    save_api_key(cfg, "anthropic", "replacement-key")
    saved = path.read_bytes()
    assert saved == (
        b"# keep this comment\n\nOTHER=\"first line\nANTHROPIC_API_KEY=inside-value\nlast line\"\n"
        b"END=keep\nANTHROPIC_API_KEY=replacement-key\n"
    )
    forget_api_key(cfg, "anthropic")
    assert path.read_bytes() == (
        b"# keep this comment\n\nOTHER=\"first line\nANTHROPIC_API_KEY=inside-value\nlast line\"\nEND=keep\n"
    )


def test_bom_prefixed_first_key_is_replaced(tmp_path):
    cfg = config_at(tmp_path)
    path = tmp_path / ".env"
    path.write_bytes(b"\xef\xbb\xbfANTHROPIC_API_KEY=old-value\n# keep\n\nOTHER=value\n")
    save_api_key(cfg, "anthropic", "replacement-key")
    assert path.read_bytes() == b"\xef\xbb\xbf# keep\n\nOTHER=value\nANTHROPIC_API_KEY=replacement-key\n"
    forget_api_key(cfg, "anthropic")
    assert path.read_bytes() == b"\xef\xbb\xbf# keep\n\nOTHER=value\n"


def test_whitespace_only_lines_before_a_removed_key_are_kept(tmp_path):
    cfg = config_at(tmp_path)
    path = tmp_path / ".env"
    path.write_bytes(b"A=1\n  \n\t\nANTHROPIC_API_KEY=old-value\nB=2\n")
    forget_api_key(cfg, "anthropic")
    assert path.read_bytes() == b"A=1\n  \n\t\nB=2\n"
    save_api_key(cfg, "anthropic", "new-key-value")
    assert path.read_bytes() == b"A=1\n  \n\t\nB=2\nANTHROPIC_API_KEY=new-key-value\n"


def test_forget_waits_for_dotenv_load_to_finish(tmp_path, monkeypatch):
    import mentor.config as config

    cfg = config_at(tmp_path)
    monkeypatch.delenv("MENTOR_SKIP_DOTENV", raising=False)
    path = tmp_path / ".env"
    path.write_text("ANTHROPIC_API_KEY=stored-key-value\n", encoding="utf-8")
    started = threading.Event()
    release = threading.Event()
    forget_started = threading.Event()

    def slow_load(*args, **kwargs):
        started.set()
        release.wait()
        os.environ["ANTHROPIC_API_KEY"] = "stored-key-value"

    monkeypatch.setattr(config, "load_dotenv", slow_load)
    load_thread = threading.Thread(target=config.load_env_file, args=(cfg,))
    forget_thread = threading.Thread(
        target=lambda: (forget_started.set(), forget_api_key(cfg, "anthropic"))
    )
    load_thread.start()
    assert started.wait(timeout=2)
    forget_thread.start()
    assert forget_started.wait(timeout=2)
    release.set()
    load_thread.join(timeout=2)
    forget_thread.join(timeout=2)
    assert not load_thread.is_alive() and not forget_thread.is_alive()
    assert "ANTHROPIC_API_KEY" not in os.environ
    assert "ANTHROPIC_API_KEY" not in path.read_text(encoding="utf-8")


def test_atomic_write_failure_does_not_close_transferred_fd(tmp_path, monkeypatch):
    import mentor.config as config

    path = tmp_path / ".env"
    path.write_text("OTHER=keep\n", encoding="utf-8")
    original_close = os.close
    closed: list[int] = []

    def track_close(fd: int):
        closed.append(fd)
        original_close(fd)

    def fail_replace(*args, **kwargs):
        raise OSError("replace failed")

    monkeypatch.setattr(config.os, "close", track_close)
    monkeypatch.setattr(config.os, "replace", fail_replace)
    with pytest.raises(OSError, match="replace failed"):
        config._replace_env_file(path, b"OTHER=changed\n")
    assert closed == []
    assert path.read_text(encoding="utf-8") == "OTHER=keep\n"
    assert list(tmp_path.glob(".env.*")) == []
