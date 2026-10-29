from pathlib import Path


def test_key_access_is_isolated_to_config_module() -> None:
    root = Path(__file__).resolve().parents[1]
    for path in root.rglob("*.py"):
        if ".venv" in path.parts or "tests" in path.parts or path == root / "mentor" / "config.py":
            continue
        text = path.read_text(encoding="utf-8")
        assert "DEEPSEEK_API_KEY" not in text, path
        assert "ANTHROPIC_API_KEY" not in text, path
        assert "os.environ" not in text, path
        assert "getenv" not in text, path
