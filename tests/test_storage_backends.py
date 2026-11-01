"""Shared behavioral checks for both supported storage backends."""

from dataclasses import replace

import pytest

from mentor.config import load_config
from mentor.models import Project
from mentor.storage.backend import StoreError, valid_attempt
from mentor.storage.file_store import FileStore
from mentor.storage.snapshot import project_for_storage
from mentor.storage.sql_store import SqlStore, make_engine


@pytest.fixture(params=["file", "sql"])
def store(request, tmp_path):
    cfg = load_config().storage
    if request.param == "file":
        return FileStore(tmp_path / "projects", cfg)
    return SqlStore(make_engine(f"sqlite:///{tmp_path / 'db.sqlite'}"), cfg)


def test_project_round_trip_order_upsert_and_delete(store):
    older = Project.new("Older")
    older.updated_at = "2026-01-01T00:00:00+00:00"
    newer = Project.new("Newer")
    newer.updated_at = "2026-02-01T00:00:00+00:00"
    store.save_project("local", older, "old memory")
    store.save_project("local", newer, "memory")
    store.save_project("local", newer, "replaced memory")
    assert [row.id for row in store.list_projects("local")] == [newer.id, older.id]
    loaded, memory = store.load_project("local", newer.id)
    assert loaded.to_dict() == newer.to_dict()
    assert memory == "replaced memory"
    store.delete_project("local", newer.id)
    assert [row.id for row in store.list_projects("local")] == [older.id]


def test_ids_are_rejected_before_storage_io(store):
    for bad in ("../x", "A" * 32, "a" * 31):
        with pytest.raises(StoreError) as err:
            store.load_project("local", bad)
        assert err.value.kind == "invalid"
    project = Project.new("Unused")
    project.id = "../x"
    with pytest.raises(StoreError, match="invalid"):
        store.save_project("local", project, "")
    with pytest.raises(StoreError, match="invalid"):
        store.delete_project("local", "../x")
    with pytest.raises(KeyError):
        store.save_state("local", "unknown", {})


def test_bad_ids_and_owners_are_rejected_before_backend_io(store, monkeypatch):
    if isinstance(store, FileStore):
        original = store._owner
        monkeypatch.setattr(
            store, "_owner", lambda _owner: (_ for _ in ()).throw(AssertionError("filesystem path built"))
        )
        with pytest.raises(StoreError, match="invalid"):
            store.load_project("local", "../x")
        monkeypatch.setattr(store, "_owner", original)
        with pytest.raises(StoreError, match="invalid"):
            store.list_projects("local\n")
    else:
        monkeypatch.setattr(
            store.engine, "connect", lambda: (_ for _ in ()).throw(AssertionError("SQL queried"))
        )
        with pytest.raises(StoreError, match="invalid"):
            store.list_projects("UPPER@example.test")
        with pytest.raises(StoreError, match="invalid"):
            store.delete_project("local", "../x")


def test_attempts_are_validated_trimmed_and_returned_oldest_first(store):
    store.cfg = replace(store.cfg, max_practice_attempts=2)
    for day in range(1, 4):
        store.add_attempt(
            "local",
            {
                "ts": f"2026-01-0{day}T00:00:00+00:00",
                "mode": "daily",
                "item_id": str(day),
                "skill": "register",
                "score": 80,
                "passed": True,
                "issue_kinds": [],
                "seconds": 1.0,
            },
        )
    assert [row["item_id"] for row in store.attempts("local")] == ["2", "3"]
    assert all(len(row["attempt_id"]) == 32 for row in store.attempts("local"))
    store.add_attempt("local", store.attempts("local")[-1])
    assert [row["item_id"] for row in store.attempts("local")] == ["2", "3"]
    bad = {
        "ts": "yesterday",
        "mode": "nonsense",
        "item_id": "x",
        "skill": "mystery",
        "score": None,
        "passed": True,
        "issue_kinds": [],
        "seconds": 1.0,
    }
    with pytest.raises(StoreError, match="invalid"):
        store.add_attempt("local", bad)
    assert [row["item_id"] for row in store.attempts("local")] == ["2", "3"]


def test_attempt_skills_are_valid_for_the_selected_gym_mode():
    from mentor.storage.backend import ensure_attempt_id

    base = {
        "ts": "2026-01-01T00:00:00+00:00",
        "mode": "drill",
        "item_id": "x",
        "skill": "contractions",
        "score": 80,
        "passed": True,
        "issue_kinds": [],
        "seconds": 1.0,
    }
    assert valid_attempt(ensure_attempt_id(base))
    assert not valid_attempt(ensure_attempt_id({**base, "skill": "grammar"}))


def test_legacy_file_attempts_get_a_stable_generated_id(tmp_path):
    import json

    store = FileStore(tmp_path / "projects", load_config().storage)
    owner_dir = store._owner("local")
    owner_dir.mkdir(parents=True)
    legacy = {
        "ts": "2026-01-01T00:00:00+00:00",
        "mode": "drill",
        "item_id": "s1",
        "skill": "contractions",
        "score": 90,
        "passed": True,
        "issue_kinds": [],
        "seconds": 2.0,
    }
    (owner_dir / "practice_attempts.jsonl").write_text(json.dumps(legacy) + "\n")
    first, second = store.attempts("local")[0], store.attempts("local")[0]
    assert len(first["attempt_id"]) == 32 and first["attempt_id"] == second["attempt_id"]


def test_projects_practice_and_state_are_scoped_by_owner(store):
    project = Project.new("Private")
    store.save_project("a@example.test", project, "private")
    assert store.list_projects("b@example.test") == []
    with pytest.raises(StoreError, match="not_found"):
        store.load_project("b@example.test", project.id)
    other = Project.new("Other")
    other.id = project.id
    store.save_project("b@example.test", other, "other")
    assert store.load_project("a@example.test", project.id)[0].name == "Private"
    assert store.load_project("a@example.test", project.id)[1] == "private"
    store.delete_project("b@example.test", project.id)
    assert store.load_project("a@example.test", project.id)[1] == "private"
    store.add_attempt(
        "a@example.test",
        {
            "ts": "2026-01-01",
            "mode": "drill",
            "item_id": "x",
            "skill": "contractions",
            "score": None,
            "passed": True,
            "issue_kinds": [],
            "seconds": 1.0,
        },
    )
    assert len(store.attempts("a@example.test")) == 1
    assert store.attempts("b@example.test") == []
    store.save_state("a@example.test", "gym_weak", {"x": 1})
    assert store.load_state("a@example.test", "gym_weak") == {"x": 1}
    assert store.load_state("b@example.test", "gym_weak") == {}
    with pytest.raises(KeyError):
        store.load_state("local", "not_allowed")


def test_sql_transcript_snapshot_obeys_opt_in():
    project = Project.new("Qual")
    project.methods.transcripts = [
        {"id": "t1", "name": "Interview", "text": "First paragraph.\n\nSecond paragraph."}
    ]
    project.methods.codebook = [{"id": "c1", "name": "Topic"}]
    project.methods.codings = [{"transcript_id": "t1", "segment": 1, "code_ids": ["c1"]}]
    stripped = project_for_storage(project, "sql")
    assert stripped["methods"]["transcripts"][0]["text"] == ""
    assert stripped["methods"]["transcripts"][0]["segment_count"] == 2
    restored = Project.from_dict(stripped)
    assert restored.methods.codings == project.methods.codings
    assert restored.methods.transcripts[0]["text_omitted"] is True
    round_trip_snapshot = project_for_storage(restored, "sql")
    assert round_trip_snapshot["methods"]["transcripts"][0]["segment_count"] == 2
    assert Project.from_dict(round_trip_snapshot).methods.codings == project.methods.codings
    project.save_transcripts = True
    assert project_for_storage(project, "sql")["methods"]["transcripts"][0]["text"] == (
        "First paragraph.\n\nSecond paragraph."
    )
    assert project_for_storage(project, "file")["methods"]["transcripts"][0]["text"] == (
        "First paragraph.\n\nSecond paragraph."
    )
    project.methods.transcripts[0]["text"] = ""
    assert Project.from_dict(project.to_dict()).methods.transcripts[0]["text"] == ""


def test_transcript_opt_out_is_persisted_through_real_sql_store(tmp_path):
    cfg = load_config().storage
    store = SqlStore(make_engine(f"sqlite:///{tmp_path / 'transcripts.sqlite'}"), cfg)
    project = Project.new("Qual")
    project.methods.transcripts = [
        {"id": "t1", "name": "Interview", "text": "One.\n\nTwo.", "segment_mode": "paragraph"}
    ]
    project.methods.codebook = [{"id": "c1", "name": "Topic"}]
    project.methods.codings = [{"transcript_id": "t1", "segment": 1, "code_ids": ["c1"]}]
    snapshot = project_for_storage(project, "sql")
    meta = {
        "name": project.name,
        "stage_id": project.current_stage_id,
        "progress": project.overall_progress(),
        "updated_at": project.updated_at,
    }
    store.save_snapshot(
        "local",
        project.id,
        meta,
        __import__("json").dumps(snapshot, ensure_ascii=False, separators=(",", ":")),
        "",
    )
    restored, _ = store.load_project("local", project.id)
    assert restored.methods.transcripts[0]["text"] == ""
    assert restored.methods.transcripts[0]["text_omitted"] is True
    assert restored.methods.codings == project.methods.codings


def test_public_sql_save_project_applies_transcript_opt_out_and_keeps_codings(tmp_path):
    cfg = load_config().storage
    store = SqlStore(make_engine(f"sqlite:///{tmp_path / 'public-save.sqlite'}"), cfg)
    project = Project.new("Qual")
    project.methods.transcripts = [{"id": "t1", "name": "Interview", "text": "First.\n\nSecond."}]
    project.methods.codebook = [{"id": "c1", "name": "Topic"}]
    project.methods.codings = [{"transcript_id": "t1", "segment": 1, "code_ids": ["c1"]}]

    store.save_project("local", project, "")

    restored, _ = store.load_project("local", project.id)
    assert restored.methods.transcripts[0]["text"] == ""
    assert restored.methods.codings == project.methods.codings


def test_sql_store_rejects_existing_attempt_table_without_attempt_id(tmp_path):
    from sqlalchemy import create_engine, text

    engine = create_engine(f"sqlite:///{tmp_path / 'legacy-attempts.sqlite'}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE practice_attempts (row_id INTEGER PRIMARY KEY, email TEXT NOT NULL, "
            "ts TEXT, mode TEXT, item_id TEXT, skill TEXT, score INTEGER, passed BOOLEAN, "
            "issue_kinds TEXT, seconds FLOAT)"
        ))

    with pytest.raises(StoreError, match="unavailable"):
        SqlStore(engine, load_config().storage)


def test_file_store_keeps_transcript_text_without_an_opt_in(tmp_path):
    store = FileStore(tmp_path / "projects", load_config().storage)
    project = Project.new("Local transcript")
    project.methods.transcripts = [
        {"id": "t1", "name": "Interview", "text": "Local text", "segment_mode": "paragraph"}
    ]
    store.save_project("local", project, "")
    restored, _ = store.load_project("local", project.id)
    assert restored.save_transcripts is False
    assert restored.methods.transcripts[0]["text"] == "Local text"


def test_import_save_path_applies_sql_transcript_privacy(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from mentor.ui import persistence

    cfg = load_config()
    cfg = replace(cfg, storage=replace(cfg.storage, backend="sql"))
    store = SqlStore(make_engine(f"sqlite:///{tmp_path / 'import.sqlite'}"), cfg.storage)
    project = Project.new("Imported")
    project.methods.transcripts = [
        {"id": "t1", "name": "Interview", "text": "First.\n\nSecond.", "segment_mode": "paragraph"}
    ]
    project.methods.codebook = [{"id": "c1", "name": "Topic"}]
    project.methods.codings = [{"transcript_id": "t1", "segment": 1, "code_ids": ["c1"]}]
    monkeypatch.setattr(persistence, "st", SimpleNamespace(session_state={}))
    persistence._save_project_snapshot(store, "local", project, cfg)
    restored, _ = store.load_project("local", project.id)
    assert restored.methods.transcripts[0]["text"] == ""
    assert restored.methods.codings == project.methods.codings


def test_corrupt_file_metadata_falls_back_to_project(tmp_path):
    cfg = load_config().storage
    store = FileStore(tmp_path / "projects", cfg)
    project = Project.new("Metadata repair")
    store.save_project("local", project, "")
    meta = tmp_path / "projects" / "local" / project.id / "meta.json"
    meta.write_text('{"id":"bad","name":[],"stage_id":"nope","progress":-1,"updated_at":"bad"}')
    rows = store.list_projects("local")
    assert len(rows) == 1 and rows[0].id == project.id and rows[0].name == project.name
    assert __import__("json").loads(meta.read_text())["id"] == project.id


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "f" * 32),
        ("name", "n" * 81),
        ("stage_id", "unknown"),
        ("progress", True),
        ("progress", 101),
        ("updated_at", "not-an-iso-date"),
    ],
)
def test_each_invalid_file_meta_field_falls_back_to_project(tmp_path, field, value):
    import json

    store = FileStore(tmp_path / "projects", load_config().storage)
    project = Project.new("Metadata source")
    store.save_project("local", project, "")
    path = tmp_path / "projects" / "local" / project.id / "meta.json"
    meta = json.loads(path.read_text())
    meta[field] = value
    path.write_text(json.dumps(meta))
    assert store.list_projects("local")[0].name == project.name


def test_corrupt_project_and_state_rows_are_skipped_or_empty(tmp_path):
    cfg = load_config().storage
    store = FileStore(tmp_path / "projects", cfg)
    project = Project.new("Corrupt")
    store.save_project("local", project, "")
    path = tmp_path / "projects" / "local" / project.id / "project.json"
    path.write_text("{broken")
    # The cached, valid metadata remains listable; loading the corrupt payload is rejected.
    assert store.list_projects("local")[0].id == project.id
    with pytest.raises(StoreError, match="invalid"):
        store.load_project("local", project.id)
    state = tmp_path / "projects" / "local" / "state" / "gym_weak.json"
    state.parent.mkdir(parents=True)
    state.write_text("[]")
    assert store.load_state("local", "gym_weak") == {}


def test_sql_rejects_project_payload_with_mismatched_id(tmp_path):
    from sqlalchemy import update

    from mentor.storage.sql_store import projects

    store = SqlStore(make_engine(f"sqlite:///{tmp_path / 'mismatch.sqlite'}"), load_config().storage)
    project = Project.new("SQL row")
    store.save_project("local", project, "")
    other = Project.new("Different")
    with store.engine.begin() as conn:
        conn.execute(
            update(projects)
            .where(projects.c.id == project.id)
            .values(data_json=__import__("json").dumps(other.to_dict()))
        )
    with pytest.raises(StoreError, match="invalid"):
        store.load_project("local", project.id)


def test_corrupt_sql_state_is_returned_as_empty(tmp_path):
    from sqlalchemy import update

    from mentor.storage.sql_store import user_state

    store = SqlStore(make_engine(f"sqlite:///{tmp_path / 'state-corrupt.sqlite'}"), load_config().storage)
    store.save_state("local", "gym_weak", {"ok": True})
    with store.engine.begin() as conn:
        conn.execute(update(user_state).where(user_state.c.email == "local").values(value_json="not-json"))
    assert store.load_state("local", "gym_weak") == {}


@pytest.mark.parametrize("backend", ["file", "sql"])
def test_project_limit_and_size_limit(backend, tmp_path):
    cfg = replace(load_config().storage, max_projects=1, max_project_bytes=1500)
    store = (
        FileStore(tmp_path / "projects", cfg)
        if backend == "file"
        else SqlStore(make_engine(f"sqlite:///{tmp_path / 'limit.sqlite'}"), cfg)
    )
    project = Project.new("One")
    store.save_project("local", project, "")
    store.save_project("local", project, "")
    with pytest.raises(StoreError) as error:
        store.save_project("local", Project.new("Two"), "")
    assert error.value.kind == "limit"
    project.messages = []
    project.name = "x" * 2000
    with pytest.raises(StoreError) as error:
        store.save_project("local", project, "")
    assert error.value.kind == "too_large"


def test_failing_sql_url_is_never_echoed():
    url = "postgresql://u:s3cretPW@127.0.0.1:1/db"
    with pytest.raises(StoreError) as error:
        make_engine(url)
    assert "s3cretPW" not in str(error.value) + repr(error.value)
    assert "127.0.0.1" not in str(error.value) + repr(error.value)
