from types import SimpleNamespace

import pytest

from mentor.models import Project
from mentor.ui import persistence


class FakeStore:
    def __init__(self):
        self.projects = {}
        self.project_saves = []
        self.state_saves = []
        self.states = {}
        self.loads = []
        self.attempt_rows = []
        self.attempt_rows = []
        self.fail_attempt_once = False

    def save_project(self, owner, project, memory):
        self.project_saves.append((owner, project.id, memory))
        self.projects[(owner, project.id)] = (project, memory)

    def save_snapshot(self, owner, project_id, meta, data_json, memory):
        self.project_saves.append((owner, project_id, memory, data_json))
        self.projects[(owner, project_id)] = (data_json, memory)

    def load_project(self, owner, project_id):
        return self.projects[(owner, project_id)]

    def save_state(self, owner, name, value):
        self.state_saves.append((owner, name, value))
        self.states[name] = value

    def load_state(self, owner, name):
        self.loads.append(name)
        return self.states.get(name, {})

    def attempts(self, owner):
        return [row for row in self.attempt_rows]

    def add_attempt(self, owner, value):
        if self.fail_attempt_once:
            self.fail_attempt_once = False
            from mentor.storage.backend import StoreError

            raise StoreError("unavailable")
        self.attempt_rows.append((owner, value))


class FakeSessionState(dict):
    def __getattr__(self, name):
        return self[name]

    def __setattr__(self, name, value):
        self[name] = value


def _cfg():
    return SimpleNamespace(
        storage=SimpleNamespace(
            backend="file",
            max_project_bytes=8_000_000,
            max_import_bytes=8_000_000,
            max_projects=30,
            max_practice_attempts=5000,
            projects_dir=__import__("pathlib").Path("projects"),
            database_url_env="DATABASE_URL",
        ),
        assistant=SimpleNamespace(cache_entries=10, live_cache_entries=10),
        gym=SimpleNamespace(cache_entries=10),
        stages=SimpleNamespace(cache_entries=10),
        methods=SimpleNamespace(cache_entries=10),
    )


def _state(monkeypatch, project, store):
    state = FakeSessionState(
        {
            "project": project,
            "_project_store": store,
            "_storage_owner": "local",
            "_saved_project_fingerprint": persistence._fingerprint(
                persistence.project_for_storage(project, "file")
            ),
            "_saved_prefs_fingerprint": persistence._fingerprint(
                {"ui_language": "en", "guide_hint_hidden": False}
            ),
            "_saved_llm_fingerprint": persistence._fingerprint({}),
            "_saved_gym_progress_fingerprint": persistence._fingerprint({}),
        }
    )
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state=state))
    return state


def test_autosave_skips_unchanged_project_and_saves_one_change(monkeypatch):
    project = Project.new("Paper")
    store = FakeStore()
    state = _state(monkeypatch, project, store)

    persistence.autosave(_cfg())
    assert store.project_saves == []

    project.details.topic = "A new topic"
    persistence.autosave(_cfg())
    assert len(store.project_saves) == 1
    assert store.project_saves[0][1] == project.id
    assert project.updated_at
    assert state["_saved_project_fingerprint"] == persistence._fingerprint(
        persistence.project_for_storage(project, "file")
    )


def test_autosave_saves_in_place_nested_stage_work_edit_and_reload(monkeypatch):
    project, store = Project.new("Paper"), FakeStore()
    state = _state(monkeypatch, project, store)
    state["_saved_project_fingerprint"] = ""
    persistence.autosave(_cfg())
    assert len(store.project_saves) == 1
    snapshot = project.to_dict()
    project.stage_work.setdefault("outline", {}).setdefault("sections", []).append(
        {"id": "new", "heading": "New section"}
    )
    assert snapshot["stage_work"].get("outline", {}).get("sections", []) == []

    persistence.autosave(_cfg())

    assert len(store.project_saves) == 2
    saved_json, _ = store.projects[("local", project.id)]
    restored = Project.from_dict(__import__("json").loads(saved_json))
    assert restored.stage_work["outline"]["sections"] == [
        {"id": "new", "type_section_id": "", "heading": "New section", "target_words": 0}
    ]
    assert state["_saved_project_fingerprint"]


def test_repeated_unchanged_autosaves_make_no_store_calls(monkeypatch):
    project, store = Project.new("Paper"), FakeStore()
    _state(monkeypatch, project, store)
    persistence.autosave(_cfg())
    totals = (len(store.project_saves), len(store.state_saves), len(store.attempt_rows))
    persistence.autosave(_cfg())
    persistence.autosave(_cfg())
    assert (len(store.project_saves), len(store.state_saves), len(store.attempt_rows)) == totals


def test_srs_and_weak_state_failures_are_independent(monkeypatch):
    project, store = Project.new("Paper"), FakeStore()
    state = _state(monkeypatch, project, store)
    state["_state_load_errors"] = set()
    original = store.save_state

    def fail_srs(owner, name, value):
        if name == "srs_state":
            from mentor.storage.backend import StoreError

            raise StoreError("unavailable")
        original(owner, name, value)

    store.save_state = fail_srs
    persistence._flush_practice(store, "local", _cfg())
    assert state["_srs_save_error"] == "unavailable"
    assert "_weak_save_error" not in state


def test_autosave_records_safe_error_then_clears_it_after_success(monkeypatch):
    project = Project.new("Paper")
    store = FakeStore()
    state = _state(monkeypatch, project, store)
    original = store.save_snapshot

    def fail(*_args):
        from mentor.storage.backend import StoreError

        raise StoreError("unavailable")

    store.save_snapshot = fail
    project.details.topic = "Changed"
    persistence.autosave(_cfg())
    assert state["save_error"] == "unavailable"

    store.save_snapshot = original
    persistence.autosave(_cfg())
    assert "save_error" not in state
    assert len(store.project_saves) == 1


def test_switch_clears_project_widgets_and_keeps_account_state(monkeypatch):
    current = Project.new("Current")
    target = Project.new("Target")
    store = FakeStore()
    store.projects[("local", target.id)] = (target, "")
    state = _state(monkeypatch, current, store)
    state.update(
        {
            "_app_config": _cfg(),
            "details-name": "Current",
            "stage-work-outline": {"draft": "old"},
            "chat-input": "unsent",
            "draft": "session draft",
            "ui_language": "vi",
            "assistant_cache": {},
            "save_error": "unavailable",
        }
    )
    state["_saved_prefs_fingerprint"] = persistence._fingerprint(
        {"ui_language": "vi", "guide_hint_hidden": False}
    )

    persistence.switch_project(target.id)

    assert state["project"].id == target.id
    assert all(key not in state for key in ("details-name", "stage-work-outline", "chat-input", "draft"))
    assert state["ui_language"] == "vi"
    assert state["assistant_cache"] == {}
    assert "save_error" not in state


def test_failed_srs_load_survives_activation_then_merges_and_saves_after_retry(monkeypatch):
    project, target, store = Project.new("Current"), Project.new("Next"), FakeStore()
    store.states["srs_state"] = {"stored": {"box": 1, "reviews": 0, "lapses": 0, "due": "2026-12-01"}}
    store.fail_srs_load_once = True
    original_load = store.load_state

    def flaky_load(owner, name):
        if name == "srs_state" and getattr(store, "fail_srs_load_once", False):
            store.fail_srs_load_once = False
            from mentor.storage.backend import StoreError

            raise StoreError("unavailable")
        return original_load(owner, name)

    store.load_state = flaky_load
    state = _state(monkeypatch, project, store)
    state.update(
        {
            "_app_config": _cfg(),
            "srs_state": {
                "session": {"box": 2, "reviews": 1, "lapses": 0, "due": "2026-12-02"}
            },
        }
    )
    persistence._recover_account_state(store, "local", _cfg())
    assert "srs_state" in state["_state_load_errors"]
    persistence.activate_project(target, saved=True)
    assert "srs_state" in state["_state_load_errors"]

    persistence.autosave(_cfg())

    written = [value for _, name, value in store.state_saves if name == "srs_state"]
    assert written == [{
        "stored": {"box": 1, "reviews": 0, "lapses": 0, "due": "2026-12-01"},
        "session": {"box": 2, "reviews": 1, "lapses": 0, "due": "2026-12-02"},
    }]
    assert "srs_state" not in state["_state_load_errors"]


def test_failed_srs_load_stays_visible_and_throttles_retry_until_recovery(monkeypatch):
    from datetime import UTC, datetime, timedelta

    project, store = Project.new("Paper"), FakeStore()
    store.states["srs_state"] = {
        "stored": {"box": 1, "reviews": 0, "lapses": 0, "due": "2026-12-01"}
    }
    state = _state(monkeypatch, project, store)
    state["_account_state_recovered"] = True
    state["_state_load_errors"] = {"srs_state"}
    state["srs_state"] = {
        "session": {"box": 2, "reviews": 1, "lapses": 0, "due": "2026-12-02"}
    }
    now = [datetime.now(UTC)]

    class Clock:
        @staticmethod
        def now(tz=None):
            return now[0].astimezone(tz) if tz else now[0].replace(tzinfo=None)

    monkeypatch.setattr(persistence, "datetime", Clock)
    original_load = store.load_state

    def fail_srs(owner, name):
        if name == "srs_state":
            store.loads.append(name)
            from mentor.storage.backend import StoreError

            raise StoreError("unavailable")
        return original_load(owner, name)

    store.load_state = fail_srs
    for _ in range(2):
        persistence.autosave(_cfg())
        assert "srs_state" in state["_state_load_errors"]
        assert state["save_error"] == "unavailable"
        assert state["_storage_error"] is True
        assert persistence.storage_error_text(state["save_error"]) == "Saving is unavailable right now."
    assert store.loads.count("srs_state") == 1
    assert not any(name == "srs_state" for _, name, _ in store.state_saves)

    now[0] += timedelta(seconds=29)
    persistence.autosave(_cfg())
    assert store.loads.count("srs_state") == 1
    now[0] += timedelta(seconds=1)
    store.load_state = original_load
    persistence.autosave(_cfg())

    assert store.loads.count("srs_state") == 2
    assert state["srs_state"] == {
        "stored": {"box": 1, "reviews": 0, "lapses": 0, "due": "2026-12-01"},
        "session": {"box": 2, "reviews": 1, "lapses": 0, "due": "2026-12-02"},
    }
    assert [value for _, name, value in store.state_saves if name == "srs_state"] == [
        state["srs_state"]
    ]
    assert not state["_state_load_errors"]
    assert state["_storage_error"] is False
    assert "save_error" not in state


def test_recovery_marks_merged_cache_dirty_for_next_autosave(monkeypatch):
    project, store = Project.new("Paper"), FakeStore()
    store.states["llm_caches"] = {"assistant_cache": {"stored": {"suggestions": [], "dropped": 0}}}
    state = _state(monkeypatch, project, store)
    from mentor.writing.assistant import CheckResult

    state["assistant_cache"] = {"session": CheckResult((), 0)}

    persistence._recover_account_state(store, "local", _cfg())
    persistence.autosave(_cfg())

    saved = [value for _, name, value in store.state_saves if name == "llm_caches"]
    assert len(saved) == 1
    assert set(saved[0]["assistant_cache"]) == {"stored", "session"}


def test_recovery_drops_invalid_gym_progress_before_daily_mix_render(monkeypatch):
    from datetime import date

    from mentor.ui import gym

    project, store = Project.new("Paper"), FakeStore()
    store.states["gym_progress"] = {"gym_daily_done": 7}
    state = _state(monkeypatch, project, store)
    persistence._recover_account_state(store, "local", _cfg())
    assert "gym_daily_done" not in state
    state.update({"gym_daily_date": date.today().isoformat(), "gym_daily_mix": []})
    monkeypatch.setattr(gym, "st", SimpleNamespace(
        session_state=state, write=lambda *_: None, caption=lambda *_: None, success=lambda *_: None
    ))
    gym._daily(None, _cfg(), SimpleNamespace(attempts=lambda: [], load_state=lambda *_: {}))


def test_switch_stays_put_when_project_save_fails(monkeypatch):
    current, target = Project.new("Current"), Project.new("Target")
    store = FakeStore()
    store.projects[("local", target.id)] = (target, "")
    state = _state(monkeypatch, current, store)
    state["_app_config"] = _cfg()
    store.save_snapshot = lambda *_args: (_ for _ in ()).throw(
        __import__("mentor.storage.backend", fromlist=["StoreError"]).StoreError("unavailable")
    )
    current.details.topic = "unsaved"
    assert not persistence.switch_project(target.id)
    assert state.project.id == current.id


def test_failed_target_load_keeps_current_project(monkeypatch):
    current, target = Project.new("Current"), Project.new("Target")
    store = FakeStore()
    store.load_project = lambda *_args: (_ for _ in ()).throw(
        __import__("mentor.storage.backend", fromlist=["StoreError"]).StoreError("not_found")
    )
    state = _state(monkeypatch, current, store)
    state["_app_config"] = _cfg()
    assert not persistence.switch_project(target.id)
    assert state.project.id == current.id and state["save_error"] == "not_found"


def test_assistant_paragraph_is_project_bound_but_controls_survive_switch(monkeypatch):
    current, target = Project.new("A"), Project.new("B")
    store = FakeStore()
    store.projects[("local", target.id)] = (target, "")
    state = _state(monkeypatch, current, store)
    state.update(
        {
            "_app_config": _cfg(),
            "assistant-text": "A paragraph",
            "assistant-text-en": "A paragraph",
            "assistant-text-vi": "A paragraph",
            "assistant_live": True,
            "assistant_kinds": ["grammar"],
            "details-name": "A",
        }
    )
    assert persistence.switch_project(target.id)
    assert "assistant-text" not in state and "assistant-text-en" not in state
    assert state["assistant_live"] is True and state["assistant_kinds"] == ["grammar"]
    assert "details-name" not in state


def test_partial_attempt_flush_is_idempotent_and_preserves_unsaved_rows(monkeypatch):
    project, store = Project.new("Paper"), FakeStore()
    state = _state(monkeypatch, project, store)
    state["gym_attempts"] = [{"attempt_id": f"id{i}", "item_id": str(i)} for i in range(3)]
    state["_saved_attempt_ids"] = set()
    state["_state_load_errors"] = set()
    calls = []

    def fail_second(owner, row):
        calls.append(row["attempt_id"])
        if len(calls) == 2:
            from mentor.storage.backend import StoreError

            raise StoreError("unavailable")
        store.attempt_rows.append((owner, row))

    store.add_attempt = fail_second
    persistence._flush_practice(store, "local", _cfg())
    assert state["_saved_attempt_ids"] == {"id0"}
    store.add_attempt = lambda owner, row: store.attempt_rows.append((owner, row))
    persistence._flush_practice(store, "local", _cfg())
    assert [row["attempt_id"] for _, row in store.attempt_rows] == ["id0", "id1", "id2"]


def test_failed_first_attempt_at_cap_is_never_trimmed_and_retries_once(monkeypatch):
    project, store = Project.new("Paper"), FakeStore()
    state = _state(monkeypatch, project, store)
    state["gym_attempts"] = [{"attempt_id": f"cap{i}", "item_id": str(i)} for i in range(3)]
    state["_saved_attempt_ids"] = set()
    state["_state_load_errors"] = set()
    state["_attempt_save_error"] = "unavailable"
    store.add_attempt = lambda *_args: (_ for _ in ()).throw(
        __import__("mentor.storage.backend", fromlist=["StoreError"]).StoreError("unavailable")
    )
    cap_cfg = _cfg()
    cap_cfg.storage.max_practice_attempts = 2
    persistence._flush_practice(store, "local", cap_cfg)
    assert len(state["gym_attempts"]) == 3
    saved = []
    store.add_attempt = lambda owner, row: saved.append(row["attempt_id"])
    persistence._flush_practice(store, "local", cap_cfg)
    assert saved == ["cap0", "cap1", "cap2"]
    assert len(state["gym_attempts"]) == 2


def test_recovery_merges_existing_account_state_before_flush(monkeypatch):

    state = FakeSessionState(
        {"srs_state": {"local": {"box": 2, "reviews": 1, "lapses": 0, "due": "2026-12-01"}}}
    )
    store = FakeStore()
    store.load_state = lambda owner, name: {
        "srs_state": {"stored": {"box": 3, "reviews": 2, "lapses": 0, "due": "2026-12-02"}},
        "gym_weak": {},
        "gym_progress": {},
        "prefs": {},
        "llm_caches": {"assistant_cache": {"stored": {"suggestions": [], "dropped": 0}}},
    }.get(name, {})
    store.attempts = lambda owner: []
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state=state))
    persistence._recover_account_state(store, "local", _cfg())
    assert set(state["srs_state"]) == {"stored", "local"}
    assert "stored" in state["assistant_cache"]


def test_snapshot_writer_uses_same_encoded_json_and_reports_attempt_size(monkeypatch):
    project, store = Project.new("Paper"), FakeStore()
    state = FakeSessionState()
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state=state))
    result = persistence._save_project_snapshot(store, "local", project, _cfg())
    assert result.used_bytes == state["_last_project_size"]
    assert result.fingerprint == persistence._fingerprint(persistence.project_for_storage(project, "file"))


def test_autosave_builds_one_snapshot_without_project_round_trip(monkeypatch):
    project, store = Project.new("Paper"), FakeStore()
    _state(monkeypatch, project, store)
    project.details.topic = "Changed once"
    original = persistence.project_for_storage
    calls = []
    monkeypatch.setattr(
        persistence, "project_for_storage", lambda *args: (calls.append(1), original(*args))[1]
    )
    monkeypatch.setattr(
        Project,
        "from_dict",
        classmethod(lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("save round trip"))),
    )
    real_dumps = persistence.json.dumps
    serialized_snapshots = []

    def count_snapshot(value, *args, **kwargs):
        if isinstance(value, dict) and value.get("schema_version") == 2:
            serialized_snapshots.append(value)
        return real_dumps(value, *args, **kwargs)

    monkeypatch.setattr(persistence.json, "dumps", count_snapshot)
    assert persistence.autosave(_cfg())
    assert calls == [1]
    assert len(serialized_snapshots) == 1


def test_size_failure_records_the_attempt_that_failed(monkeypatch):
    project, store = Project.new("Large"), FakeStore()
    state = _state(monkeypatch, project, store)
    project.name = "x" * 2000
    cfg = _cfg()
    cfg.storage.max_project_bytes = 100
    persistence.autosave(cfg)
    assert state["save_error"] == "too_large"
    assert state["_last_project_size"] > state["_project_max_size"] == 100
    monkeypatch.setattr(persistence, "t", lambda key, **values: (key, values))
    text = persistence.storage_error_text("too_large")
    assert text[1]["used"] == f"{state['_last_project_size'] / 1_000_000:.1f}"
    assert text[1]["max"] == "0.0"


def test_delete_replacement_uses_unsaved_default_on_listing_failure(monkeypatch):
    from mentor.ui.projects import _replacement_after_delete

    store = FakeStore()

    def fail(_owner):
        from mentor.storage.backend import StoreError

        raise StoreError("unavailable")

    store.list_projects = fail
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state={}))
    project, saved, error = _replacement_after_delete(store, "local", _cfg())
    assert project.name == "My research paper" and not saved and error == "unavailable"


@pytest.mark.parametrize("failure", ["load", "save_default"])
def test_delete_replacement_falls_back_if_loading_or_saving_replacement_fails(monkeypatch, failure):
    from mentor.storage.backend import ProjectMeta, StoreError
    from mentor.ui.projects import _replacement_after_delete

    store = FakeStore()
    if failure == "load":
        target = Project.new("Target")
        store.list_projects = lambda _owner: [
            ProjectMeta(
                target.id, target.name, target.current_stage_id, target.overall_progress(), target.updated_at
            )
        ]
        store.load_project = lambda *_args: (_ for _ in ()).throw(StoreError("unavailable"))
    else:
        store.list_projects = lambda _owner: []
        store.save_snapshot = lambda *_args: (_ for _ in ()).throw(StoreError("unavailable"))
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state={}))
    fallback, saved, error = _replacement_after_delete(store, "local", _cfg())
    assert isinstance(fallback, Project) and not saved and error == "unavailable"


def test_activation_resets_project_size_and_error_bookkeeping(monkeypatch):
    state = FakeSessionState(
        {
            "_app_config": _cfg(),
            "_project_save_error": "too_large",
            "save_error": "too_large",
            "_last_project_size": 99,
            "_project_max_size": 10,
            "_project_list": ["stale"],
        }
    )
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state=state))
    persistence.activate_project(Project.new("Replacement"), saved=False)
    assert not any(
        key in state
        for key in (
            "_project_save_error",
            "_last_project_size",
            "_project_max_size",
            "_project_list",
            "save_error",
        )
    )


def test_get_stores_never_surfaces_or_keys_cache_by_plain_database_url(monkeypatch, caplog):
    secret = "postgresql://student:sentinel-password@localhost:1/mentor"
    calls = []
    monkeypatch.setattr(
        persistence,
        "_cached_store",
        lambda backend, key, cfg, url: (
            calls.append((key, url))
            or (_ for _ in ()).throw(
                __import__("mentor.storage.backend", fromlist=["StoreError"]).StoreError("unavailable")
            )
        ),
    )
    monkeypatch.setattr(
        persistence,
        "st",
        SimpleNamespace(session_state=FakeSessionState(), secrets={"database": {"url": secret}}),
    )
    cfg = _cfg()
    cfg.storage.backend = "sql"
    cfg.storage.database_url_env = "DATABASE_URL"
    store, error = persistence.get_stores(cfg)
    assert store is None and "unavailable" in error.lower()
    assert calls and calls[0][1] == secret and secret not in calls[0][0] and secret not in error
    assert secret not in caplog.text


def test_store_cache_key_changes_with_database_and_limit_settings(monkeypatch):
    keys = []
    monkeypatch.setattr(
        persistence, "_cached_store", lambda backend, key, cfg, url: keys.append(key) or object()
    )
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state=FakeSessionState(), secrets={}))
    cfg = _cfg()
    cfg.storage.backend = "sql"
    persistence.get_stores(cfg)
    cfg2 = _cfg()
    cfg2.storage.backend = "sql"
    cfg2.storage.max_projects += 1
    persistence.get_stores(cfg2)
    assert len(keys) == 2 and keys[0] != keys[1]


def test_database_secret_precedes_environment_and_environment_is_fallback(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///environment.db")
    requests = []
    monkeypatch.setattr(
        persistence,
        "_cached_store",
        lambda backend, key, cfg, url: requests.append((key, url)) or object(),
    )
    cfg = _cfg()
    cfg.storage.backend = "sql"
    monkeypatch.setattr(
        persistence,
        "st",
        SimpleNamespace(
            session_state=FakeSessionState(), secrets={"database": {"url": "sqlite:///secret.db"}}
        ),
    )
    persistence.get_stores(cfg)
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state=FakeSessionState(), secrets={}))
    persistence.get_stores(cfg)
    assert requests[0][1] == "sqlite:///secret.db"
    assert requests[1][1] == "sqlite:///environment.db"
    assert all(url not in key for key, url in requests)


def test_file_store_cache_key_changes_with_resolved_root(monkeypatch, tmp_path):
    keys = []
    monkeypatch.setattr(
        persistence, "_cached_store", lambda backend, key, cfg, url: keys.append(key) or object()
    )
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state=FakeSessionState(), secrets={}))
    cfg = _cfg()
    cfg.storage.projects_dir = tmp_path / "one"
    persistence.get_stores(cfg)
    cfg.storage.projects_dir = tmp_path / "two"
    persistence.get_stores(cfg)
    assert len(keys) == 2 and keys[0] != keys[1]


def test_failed_practice_attempt_retries_and_keeps_its_own_error(monkeypatch):
    project = Project.new("Paper")
    store = FakeStore()
    state = _state(monkeypatch, project, store)
    state["gym_attempts"] = [
        {
            "ts": "2026-01-01",
            "mode": "daily",
            "item_id": "x",
            "skill": "grammar",
            "score": None,
            "passed": True,
            "issue_kinds": [],
            "seconds": 1.0,
        }
    ]
    store.fail_attempt_once = True
    persistence._flush_practice(store, "local", _cfg())
    assert state["_attempt_save_error"] == "unavailable"
    persistence._flush_practice(store, "local", _cfg())
    assert "_attempt_save_error" not in state
    assert len(store.attempt_rows) == 1
