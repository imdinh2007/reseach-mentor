from dataclasses import replace

from mentor.config import load_config
from mentor.storage.paths import atomic_write_text, project_dir, project_slug


def test_project_slug_handles_unicode_traversal_and_empty_names() -> None:
    assert project_slug("Crème brûlée") == "creme-brulee"
    assert project_slug("../x") == "x"
    assert project_slug("!!!") == "untitled-project"
    assert len(project_slug("a" * 100)) == 60


def test_project_dir_does_not_create_folder(tmp_path) -> None:
    cfg = replace(load_config(), storage=replace(load_config().storage, projects_dir=tmp_path / "projects"))
    target = project_dir(cfg, "Paper")
    assert target == tmp_path / "projects" / "paper"
    assert not target.exists()


def test_atomic_write_text_creates_parents_and_replaces_file(tmp_path) -> None:
    target = tmp_path / "nested" / "memory.md"
    atomic_write_text(target, "first")
    atomic_write_text(target, "second")
    assert target.read_text(encoding="utf-8") == "second"
    assert list(target.parent.iterdir()) == [target]
