import os
from pathlib import Path

import pytest

os.environ["MENTOR_SKIP_DOTENV"] = "1"


@pytest.fixture(autouse=True)
def isolate_app_storage(tmp_path, monkeypatch):
    """Give AppTests a fresh project folder now that projects survive session reloads."""
    root = Path(__file__).resolve().parents[1]
    config_text = (root / "config.toml").read_text(encoding="utf-8")
    config_text = config_text.replace(
        'projects_dir = "projects"', f'projects_dir = "{tmp_path / "projects"}"'
    )
    config_path = tmp_path / "app-config.toml"
    config_path.write_text(config_text, encoding="utf-8")
    (tmp_path / "system_prompt.txt").write_text(
        (root / "system_prompt.txt").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setenv("MENTOR_CONFIG", str(config_path))

    # Existing UI tests model reruns within one AppTest, not a returning account session.
    # Project restoration is exercised directly by persistence contract tests.
    from streamlit.testing.v1 import AppTest

    from mentor.models import Project

    original = AppTest.from_file.__func__
    AppTest._raw_from_file = original

    def from_file(cls, *args, **kwargs):
        app = original(cls, *args, **kwargs)
        app.session_state["project"] = Project.new("My research paper")
        return app

    monkeypatch.setattr(AppTest, "from_file", classmethod(from_file))


@pytest.fixture
def raw_app(monkeypatch):
    """Build a fresh AppTest without the legacy preloaded-project shortcut."""
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(AppTest, "from_file", classmethod(AppTest._raw_from_file))
    return AppTest
