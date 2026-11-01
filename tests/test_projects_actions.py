import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from mentor.config import load_config
from mentor.models import Project
from mentor.storage.backend import StoreError
from mentor.storage.file_store import FileStore
from mentor.ui import projects as projects_ui


def _store(tmp_path, max_projects=30, max_import_bytes=8_000_000):
    cfg = load_config()
    cfg = replace(
        cfg,
        storage=replace(
            cfg.storage,
            projects_dir=tmp_path / "projects",
            max_projects=max_projects,
            max_import_bytes=max_import_bytes,
        ),
    )
    return cfg, FileStore(cfg.storage.projects_dir, cfg.storage)


def test_import_gets_new_id_unique_name_and_memory_companion(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path)
    existing = Project.new("Paper")
    store.save_project("local", existing, "")
    imported = Project.new("Paper")
    imported.memory_summary = "Keep the decision"
    imported.memory_updated_at = "2026-10-31T00:00:00+00:00"
    monkeypatch.setattr(projects_ui, "autosave", lambda _cfg: True)
    monkeypatch.setattr(projects_ui, "st", SimpleNamespace(session_state={}))

    result = projects_ui._import_project_data(json.dumps(imported.to_dict()).encode(), store, "local", cfg)

    assert result.id != imported.id and result.name == "Paper (2)"
    saved, memory = store.load_project("local", result.id)
    assert saved.name == result.name and "Keep the decision" in memory


@pytest.mark.parametrize("payload", [b"not json", b"{}"])
def test_invalid_import_leaves_storage_unchanged(tmp_path, monkeypatch, payload):
    cfg, store = _store(tmp_path)
    existing = Project.new("Current")
    store.save_project("local", existing, "")
    before = [row.id for row in store.list_projects("local")]
    monkeypatch.setattr(projects_ui, "autosave", lambda _cfg: True)
    monkeypatch.setattr(projects_ui, "st", SimpleNamespace(session_state={}))
    with pytest.raises((ValueError, json.JSONDecodeError)):
        projects_ui._import_project_data(payload, store, "local", cfg)
    assert [row.id for row in store.list_projects("local")] == before


def test_import_size_project_limit_and_current_save_failure_create_no_orphan(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, max_projects=1, max_import_bytes=100_000)
    current = Project.new("Current")
    store.save_project("local", current, "")
    incoming = Project.new("Incoming")
    payload = json.dumps(incoming.to_dict()).encode()
    monkeypatch.setattr(projects_ui, "st", SimpleNamespace(session_state={}))
    monkeypatch.setattr(projects_ui, "autosave", lambda _cfg: True)
    with pytest.raises(StoreError, match="limit"):
        projects_ui._import_project_data(payload, store, "local", cfg)
    assert [row.id for row in store.list_projects("local")] == [current.id]
    tiny_cfg, _ = _store(tmp_path / "tiny", max_import_bytes=5)
    with pytest.raises(ValueError):
        projects_ui._import_project_data(payload, store, "local", tiny_cfg)

    monkeypatch.setattr(projects_ui, "autosave", lambda _cfg: False)
    roomy_cfg, _ = _store(tmp_path / "roomy")
    with pytest.raises(StoreError):
        projects_ui._import_project_data(payload, store, "local", roomy_cfg)
    assert [row.id for row in store.list_projects("local")] == [current.id]


def test_create_saves_current_first_and_does_not_orphan_on_failure(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path)
    current = Project.new("Current")
    store.save_project("local", current, "")
    monkeypatch.setattr(projects_ui, "st", SimpleNamespace(session_state={}))
    monkeypatch.setattr(projects_ui, "autosave", lambda _cfg: False)
    with pytest.raises(StoreError):
        projects_ui._create_project("New", store, "local", cfg)
    assert [row.id for row in store.list_projects("local")] == [current.id]

    monkeypatch.setattr(projects_ui, "autosave", lambda _cfg: True)
    created = projects_ui._create_project(" New ", store, "local", cfg)
    assert created.name == "New"
    assert store.load_project("local", created.id)[0].name == "New"


@pytest.mark.parametrize(
    ("language", "expected_create", "expected_import"),
    [("en", "Create", "Import project file"), ("vi", "Tạo", "Nhập tệp dự án")],
)
def test_projects_popover_labels_render_in_both_languages(
    raw_app, language, expected_create, expected_import
):
    from pathlib import Path

    app = raw_app.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=30).run()
    app.session_state["ui_language"] = language
    app.run()
    assert any(button.label == expected_create for button in app.button)
    assert any(button.label == expected_import for button in app.file_uploader)
