from types import SimpleNamespace

import pytest

from mentor.models import Project
from mentor.ui import persistence


class State(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class StartupStore:
    def __init__(self, projects=()):
        self.rows = {p.id: p for p in projects}
        self.saved = []

    def list_projects(self, owner):
        return sorted(
            [SimpleNamespace(id=p.id, updated_at=p.updated_at) for p in self.rows.values()],
            key=lambda row: row.updated_at,
            reverse=True,
        )

    def load_project(self, owner, project_id):
        return self.rows[project_id], ""

    def save_project(self, owner, project, memory):
        self.rows[project.id] = project
        self.saved.append(project)

    def save_snapshot(self, owner, project_id, meta, data_json, memory):
        import json

        self.save_project(owner, Project.from_dict(json.loads(data_json)), memory)

    def load_state(self, owner, name):
        return {}

    def save_state(self, owner, name, value):
        pass

    def attempts(self, owner):
        return []


def cfg():
    return SimpleNamespace(
        storage=SimpleNamespace(backend="file", max_practice_attempts=5000, max_project_bytes=8_000_000),
        assistant=SimpleNamespace(cache_entries=10, live_cache_entries=10),
        gym=SimpleNamespace(cache_entries=10),
        stages=SimpleNamespace(cache_entries=10),
        methods=SimpleNamespace(cache_entries=10),
    )


def prepare(monkeypatch, store):
    state = State()
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state=state))
    monkeypatch.setattr(persistence, "get_stores", lambda _cfg: (store, None))
    monkeypatch.setattr(persistence, "current_owner", lambda: "local")
    monkeypatch.setattr(persistence, "t", lambda key: "My research paper")
    return state


def test_start_session_opens_newest_and_creates_default(monkeypatch):
    older, newer = Project.new("Old"), Project.new("New")
    older.updated_at, newer.updated_at = "2026-01-01", "2026-02-01"
    store = StartupStore([older, newer])
    state = prepare(monkeypatch, store)
    persistence.start_session(cfg())
    assert state.project.id == newer.id

    store = StartupStore()
    state = prepare(monkeypatch, store)
    persistence.start_session(cfg())
    assert state.project.name == "My research paper"
    assert len(store.saved) == 1


def test_start_session_restores_practice_state_attempts_and_dates(monkeypatch):
    store = StartupStore()
    store.load_state = lambda _owner, name: {
        "srs_state": {"card-1": {"box": 2, "reviews": 1, "lapses": 0, "due": "2026-12-01"}},
        "gym_weak": {"vague_words": {"label": "Vague", "fix": "specific", "count": 1, "right_streak": 0}},
        "gym_progress": {"gym_daily_done": ["one"], "gym_daily_date": "2026-11-01"},
        "prefs": {},
        "llm_caches": {},
    }.get(name, {})
    store.attempts = lambda _owner: [
        {
            "attempt_id": "a" * 32,
            "ts": "2026-11-01T00:00:00+00:00",
            "mode": "drill",
            "item_id": "s1",
            "skill": "contractions",
            "score": 80,
            "passed": True,
            "issue_kinds": [],
            "seconds": 1.0,
        }
    ]
    state = prepare(monkeypatch, store)
    persistence.start_session(cfg())
    assert state["srs_state"]["card-1"]["box"] == 2
    assert state["gym_weak"]["vague_words"]["fix"] == "specific"
    assert state["gym_daily_done"] == ["one"] and state["gym_daily_date"] == "2026-11-01"
    assert state["gym_attempts"][0]["attempt_id"] == "a" * 32
    assert state["_saved_attempt_ids"] == {"a" * 32}


def test_start_session_falls_back_and_retries_store_after_interval(monkeypatch):
    state = prepare(monkeypatch, None)
    cfg_value = cfg()
    persistence.start_session(cfg_value)
    assert isinstance(state.project, Project)
    assert state.save_error == "unavailable"
    store = StartupStore()
    monkeypatch.setattr(persistence, "get_stores", lambda _cfg: (store, None))
    state["_stores_retry_at"] = 0
    assert persistence.autosave(cfg_value)
    assert store.saved


def test_store_outage_recovery_merges_saved_srs_before_writing(monkeypatch):
    saved_srs = {"saved-card": {"box": 3, "reviews": 2, "lapses": 0, "due": "2026-12-20"}}
    state = prepare(monkeypatch, None)
    cfg_value = cfg()
    persistence.start_session(cfg_value)
    assert state["_persistence_started"] is True
    assert state.get("_account_state_recovered") is not True

    recovered_store = StartupStore()
    recovered_store.load_state = lambda _owner, name: saved_srs if name == "srs_state" else {}
    monkeypatch.setattr(persistence, "get_stores", lambda _cfg: (recovered_store, None))
    state["_stores_retry_at"] = 0
    persistence.start_session(cfg_value)

    assert state["srs_state"] == saved_srs
    assert state["_account_state_recovered"] is True
    assert not recovered_store.saved  # Loading saved state finishes before any recovery write.


def test_store_retry_is_throttled_within_the_30_second_window(monkeypatch):
    from datetime import UTC, datetime

    state = prepare(monkeypatch, None)
    cfg_value = cfg()
    persistence.start_session(cfg_value)
    state["_stores_retry_at"] = datetime.now(UTC).timestamp()
    calls = []
    monkeypatch.setattr(persistence, "get_stores", lambda _cfg: (calls.append(1) or None, None))
    assert not persistence.autosave(cfg_value)
    assert calls == []


def test_raw_app_starts_without_injected_project(raw_app):
    from pathlib import Path

    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = raw_app.from_file(str(app_path)).run()
    assert app.session_state["project"].name == "My research paper"


def test_raw_app_renders_when_storage_is_unavailable(raw_app, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(persistence, "get_stores", lambda _cfg: (None, "unavailable"))
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = raw_app.from_file(str(app_path)).run()
    assert isinstance(app.session_state["project"], Project)
    assert any("Saving is unavailable" in str(message.value) for message in app.warning)


def test_raw_app_starts_with_invalid_utf8_attempts_and_state(raw_app, monkeypatch):
    from pathlib import Path

    from mentor.storage.file_store import FileStore

    def open_file_store(cfg_value):
        store = FileStore(cfg_value.storage.projects_dir, cfg_value.storage)
        owner_dir = store._owner("local")
        (owner_dir / "state").mkdir(parents=True)
        (owner_dir / "practice_attempts.jsonl").write_bytes(b'{"attempt_id":"broken"}\n\xff\n')
        (owner_dir / "state" / "srs_state.json").write_bytes(b'{"valid":\xff}')
        return store, None

    monkeypatch.setattr(persistence, "get_stores", open_file_store)
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = raw_app.from_file(str(app_path)).run()

    assert isinstance(app.session_state["project"], Project)
    assert not app.exception
    assert app.session_state["srs_state"] == {}
    assert app.session_state["gym_attempts"] == []


def test_raw_app_keeps_warning_visible_for_unresolved_account_state(raw_app, monkeypatch):
    from pathlib import Path

    from mentor.storage.backend import StoreError

    store = StartupStore()

    def fail_srs(_owner, name):
        if name == "srs_state":
            raise StoreError("unavailable")
        return {}

    store.load_state = fail_srs
    monkeypatch.setattr(persistence, "get_stores", lambda _cfg: (store, None))
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = raw_app.from_file(str(app_path)).run()

    for _ in range(2):
        assert app.session_state["save_error"] == "unavailable"
        assert app.session_state["_storage_error"] is True
        assert any("Saving is unavailable" in str(message.value) for message in app.warning)
        app.run()


@pytest.mark.parametrize("failure", ["list", "load", "initial_save"])
def test_startup_store_failures_leave_a_default_project(monkeypatch, failure):
    from mentor.storage.backend import StoreError

    project = Project.new("Stored")
    store = StartupStore([project])
    if failure == "list":
        store.list_projects = lambda _owner: (_ for _ in ()).throw(StoreError("unavailable"))
    elif failure == "load":
        store.load_project = lambda *_args: (_ for _ in ()).throw(StoreError("unavailable"))
    else:
        store = StartupStore()
        store.save_snapshot = lambda *_args: (_ for _ in ()).throw(StoreError("unavailable"))
    state = prepare(monkeypatch, store)
    persistence.start_session(cfg())
    assert isinstance(state.project, Project)
    assert state.save_error == "unavailable"
