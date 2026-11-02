"""The only Streamlit module that coordinates persistent stores."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

import streamlit as st

from mentor.config import storage_database_url
from mentor.i18n import t
from mentor.llm.memory import memory_markdown
from mentor.models import Project
from mentor.storage.backend import StoreError
from mentor.storage.factory import open_stores
from mentor.storage.owner import current_owner
from mentor.storage.snapshot import project_for_storage

# App preferences, credentials, caches, gym history, and save bookkeeping survive project changes.
PROJECT_SWITCH_KEEP_KEYS = frozenset(
    {
        "ui_language",
        "_rendered_ui_language",
        "_app_config",
        "llm_provider",
        "_llm_provider_canonical",
        "_provider_option_values",
        "llm-provider-en",
        "llm-provider-vi",
        "api_key_input",
        "chat_client",
        "chat_client_rev",
        "chat_client_owned",
        "guide_hint_hidden",
        "assistant_live",
        "assistant_kinds",
        "assistant_cache",
        "live_cache",
        "gym_grade_cache",
        "gym_topic_cache",
        "stage_suggest_cache",
        "methods_review_cache",
        "gym_attempts",
        "_saved_attempt_count",
        "_saved_attempt_ids",
        "srs_state",
        "gym_weak",
        "gym_daily_done",
        "gym_daily_date",
        "gym_daily_mix",
        "gym_new_cards_seen",
        "gym_new_cards_date",
        "gym_issue_counts",
        "gym_seed",
        "_saved_project_fingerprint",
        "_saved_prefs_fingerprint",
        "_saved_llm_fingerprint",
        "_saved_gym_progress_fingerprint",
        "_saved_srs_fingerprint",
        "_saved_weak_fingerprint",
        "save_error",
        "_project_store",
        "_storage_owner",
        "_persistence_started",
        "_project_list",
        "_stores_retry_at",
        "_last_project_size",
        "_project_max_size",
        "_project_save_error",
        "_prefs_save_error",
        "_cache_save_error",
        "_gym_save_error",
        "_attempt_save_error",
        "_srs_save_error",
        "_weak_save_error",
        "_state_load_errors",
        "_state_load_retry_at",
        "_hosted_email", "_hosted_role", "_hosted_key_policy", "_hosted_quota", "_hosted_session_id",
        "_hosted_cached_row", "_hosted_cached_settings", "_hosted_access_checked_at",
        "_session_claimed", "_session_taken_over", "_session_api_keys", "_session_key_revision",
        "_session_authorization_blocked",
        "_authorization_execution_id", "_authorization_result",
        "_hosted_candidate_email", "_hosted_candidate_name", "_hosted_candidate_iat",
        "_hosted_device_info", "_hosted_raw_store",
    }
)


@st.cache_resource
def _cached_store(backend: str, key: str, cfg, _url):
    del backend, key
    return open_stores(cfg, _url)


def get_stores(cfg):
    """Cache by backend and non-secret settings; never expose a raw database URL as key material."""
    try:
        secret = None
        if cfg.storage.backend == "sql":
            from mentor.hosted.secrets import secret_section

            secret = secret_section("database", st).get("url")
        url = storage_database_url(cfg.storage.database_url_env, secret)
        s = cfg.storage
        material = json.dumps(
            {
                "backend": s.backend,
                "root": str(s.projects_dir.resolve()) if s.backend == "file" else None,
                "max_projects": s.max_projects,
                "max_project_bytes": s.max_project_bytes,
                "max_import_bytes": s.max_import_bytes,
                "max_practice_attempts": s.max_practice_attempts,
                "url_hash": hashlib.sha256((url or "").encode()).hexdigest() if s.backend == "sql" else None,
            },
            sort_keys=True,
        )
        key = hashlib.sha256(material.encode()).hexdigest()
        return _cached_store(s.backend, key, cfg, url), None
    except StoreError as error:
        return None, storage_error_text(error.kind)


def storage_error_text(kind: str) -> str:
    if kind == "taken_over":
        st.session_state["_session_taken_over"] = True
        return t("hosted.taken_over")
    if kind == "too_large":
        used, maximum = (
            st.session_state.get("_last_project_size", 0),
            st.session_state.get("_project_max_size", 0),
        )
        return t("storage.error.too_large", used=f"{used / 1_000_000:.1f}", max=f"{maximum / 1_000_000:.1f}")
    return t(f"storage.error.{kind}")


def _fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def _project_content(snapshot):
    return {key: value for key, value in snapshot.items() if key != "updated_at"}


def _memory(project):
    return (
        memory_markdown(project.name, project.memory_summary, project.memory_updated_at)
        if project.memory_summary and project.memory_updated_at
        else ""
    )


def _hosted(cfg) -> bool:
    # Some storage-only callers use a small config object without deploy settings.
    return getattr(getattr(cfg, "deploy", None), "mode", "local") == "hosted"


@dataclass(frozen=True)
class SaveResult:
    fingerprint: str
    used_bytes: int


def _save_project_snapshot(store, owner, project, cfg, *, snapshot=None, encoded=None) -> SaveResult:
    """Normalize and encode once so the fingerprint, limit and store see identical bytes."""
    snapshot = snapshot if snapshot is not None else project_for_storage(project, cfg.storage.backend)
    # Keep the timestamp generated by the caller in the exact persisted snapshot.
    encoded = (
        encoded
        if encoded is not None
        else json.dumps(snapshot, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )
    used = len(encoded.encode("utf-8"))
    maximum = getattr(cfg.storage, "max_project_bytes", 8_000_000)
    st.session_state["_last_project_size"], st.session_state["_project_max_size"] = used, maximum
    if used > maximum:
        raise StoreError("too_large", used_bytes=used)
    meta = {
        "name": project.name,
        "stage_id": project.current_stage_id,
        "progress": project.overall_progress(),
        "updated_at": project.updated_at,
    }
    store.save_snapshot(owner, project.id, meta, encoded, _memory(project))
    return SaveResult(hashlib.sha256(encoded.encode("utf-8")).hexdigest(), used)


def _caps(cfg):
    return {
        "assistant_cache": cfg.assistant.cache_entries,
        "live_cache": cfg.assistant.live_cache_entries,
        "gym_grade_cache": cfg.gym.cache_entries,
        "gym_topic_cache": cfg.gym.cache_entries,
        "stage_suggest_cache": cfg.stages.cache_entries,
        "methods_review_cache": cfg.methods.cache_entries,
    }


def _valid_srs_state(raw):
    from datetime import date

    if not isinstance(raw, dict):
        return {}
    clean = {}
    for key, row in raw.items():
        if not isinstance(key, str) or not isinstance(row, dict):
            continue
        try:
            box, reviews, lapses = row.get("box", 1), row.get("reviews", 0), row.get("lapses", 0)
            if (
                any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in (box, reviews, lapses))
                or not 1 <= box <= 5
            ):
                continue
            due = row.get("due", "9999-12-31")
            date.fromisoformat(due)
            clean[key] = {"box": box, "reviews": reviews, "lapses": lapses, "due": due}
        except (TypeError, ValueError):
            continue
    return clean


def _valid_weak_state(raw):
    from datetime import date

    if not isinstance(raw, dict):
        return {}
    clean = {}
    for key, row in raw.items():
        if not isinstance(key, str) or not isinstance(row, dict):
            continue
        if not all(isinstance(row.get(field), str) for field in ("label", "fix")):
            continue
        numbers = [row.get(field, 0) for field in ("count", "right_streak")]
        if any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in numbers):
            continue
        last = row.get("last_date")
        if last is not None:
            try:
                date.fromisoformat(last)
            except (TypeError, ValueError):
                continue
        clean[key] = {
            "label": row["label"],
            "fix": row["fix"],
            "count": numbers[0],
            "right_streak": numbers[1],
            **({"last_date": last} if last else {}),
        }
    return clean


def clean_prefs(value) -> dict:
    if not isinstance(value, dict):
        return {}
    clean = {}
    if isinstance(value.get("ui_language"), str) and value["ui_language"] in {"en", "vi"}:
        clean["ui_language"] = value["ui_language"]
    if isinstance(value.get("guide_hint_hidden"), bool):
        clean["guide_hint_hidden"] = value["guide_hint_hidden"]
    return clean


def clean_gym_progress(value) -> dict:
    from datetime import date

    if not isinstance(value, dict):
        return {}
    clean = {}
    for key in ("gym_daily_done", "gym_new_cards_seen"):
        entry = value.get(key)
        if isinstance(entry, list) and all(isinstance(item, str) for item in entry):
            clean[key] = entry
    for key in ("gym_daily_date", "gym_new_cards_date"):
        entry = value.get(key)
        if isinstance(entry, str):
            try:
                date.fromisoformat(entry)
            except ValueError:
                continue
            clean[key] = entry
    counts = value.get("gym_issue_counts")
    if isinstance(counts, dict) and all(
        isinstance(name, str)
        and isinstance(count, int)
        and not isinstance(count, bool)
        and count >= 0
        for name, count in counts.items()
    ):
        clean["gym_issue_counts"] = counts
    return clean


def start_session(cfg) -> None:
    if _hosted(cfg) and not _authorize_hosted(cfg):
        return
    if st.session_state.get("_persistence_started"):
        if st.session_state.get("_project_store") is None:
            store = _acquire_store(cfg)
            if store is not None:
                owner = st.session_state.get("_storage_owner", current_owner())
                try:
                    if _hosted(cfg):
                        projects = store.list_projects(owner)
                        if projects and "project" not in st.session_state:
                            project, _ = store.load_project(owner, projects[0].id)
                            st.session_state.project = project
                    _recover_account_state(store, owner, cfg)
                    _sync_load_error_visibility()
                except StoreError as exc:
                    _record_store_error(exc)
            if store is not None:
                st.session_state["_project_store"] = store
        return
    raw_store, _ = get_stores(cfg)
    store = _session_store(raw_store, cfg) if raw_store is not None else None
    owner = current_owner()
    st.session_state["_project_store"], st.session_state["_storage_owner"] = store, owner
    st.session_state["_storage_error"] = store is None
    try:
        if store is not None and "project" not in st.session_state:
            projects = store.list_projects(owner)
            if projects:
                project, _ = store.load_project(owner, projects[0].id)
                st.session_state.project = project
                saved_snapshot = project_for_storage(project, cfg.storage.backend)
                st.session_state["_saved_project_fingerprint"] = _fingerprint(saved_snapshot)
            else:
                project = Project.new(t("project.default_name"))
                project.updated_at = datetime.now(UTC).isoformat()
                saved = _save_project_snapshot(store, owner, project, cfg)
                st.session_state.project = project
                st.session_state["_saved_project_fingerprint"] = saved.fingerprint
        if store is not None:
            _recover_account_state(store, owner, cfg)
            _sync_load_error_visibility()
    except StoreError as exc:
        if exc.kind == "taken_over":
            _record_store_error(exc)
            return
        st.session_state["save_error"] = exc.kind
        st.session_state["_storage_error"] = True
        store = None
        st.session_state["_project_store"] = None
    if "project" not in st.session_state:
        st.session_state.project = Project.new(t("project.default_name"))
    if store is None:
        st.session_state["_storage_error"] = True
        st.session_state["save_error"] = "unavailable"
    st.session_state.setdefault("_saved_project_fingerprint", "")
    st.session_state["_persistence_started"] = True


def _flush_practice(store, owner, cfg):
    attempts = st.session_state.setdefault("gym_attempts", [])
    saved_ids = st.session_state.setdefault("_saved_attempt_ids", set())
    if not isinstance(saved_ids, set):
        saved_ids = set(saved_ids)
        st.session_state["_saved_attempt_ids"] = saved_ids
    pending = (
        []
        if "attempts" in st.session_state.get("_state_load_errors", set())
        else [row for row in attempts if row.get("attempt_id") not in saved_ids]
    )
    for row in pending:
        try:
            store.add_attempt(owner, row)
            saved_ids.add(row.get("attempt_id"))
            st.session_state.pop("_attempt_save_error", None)
        except StoreError as exc:
            if exc.kind == "taken_over":
                raise
            st.session_state["_attempt_save_error"] = exc.kind
            break
    cap = getattr(cfg.storage, "max_practice_attempts", 5000)
    while len(attempts) > cap and attempts and attempts[0].get("attempt_id") in saved_ids:
        removed = attempts.pop(0)
        saved_ids.discard(removed.get("attempt_id"))
    for key, name, err in (
        ("srs_state", "srs_state", "_srs_save_error"),
        ("gym_weak", "gym_weak", "_weak_save_error"),
    ):
        if name in st.session_state.get("_state_load_errors", set()):
            continue
        value = st.session_state.get(key, {})
        fp = _fingerprint(value)
        fk = f"_{key}_fingerprint"
        if fp != st.session_state.get(fk):
            try:
                store.save_state(owner, name, value)
                st.session_state[fk] = fp
                st.session_state.pop(err, None)
            except StoreError as exc:
                if exc.kind == "taken_over":
                    raise
                st.session_state[err] = exc.kind


def autosave(cfg) -> bool:
    # Reconnect first: a failed startup must not permanently disable hosted persistence.
    store = _acquire_store(cfg)
    if store is None:
        st.session_state["save_error"] = "unavailable"
        return False
    if _hosted(cfg) and not _authorize_hosted(cfg):
        return False
    if "project" not in st.session_state:
        st.session_state.project = Project.new(t("project.default_name"))
    st.session_state["_project_store"] = store
    st.session_state["_storage_error"] = False
    owner, project = st.session_state.get("_storage_owner", current_owner()), st.session_state.project
    if not st.session_state.get("_account_state_recovered"):
        _recover_account_state(store, owner, cfg)
        _sync_load_error_visibility()
    project_saved = True
    error_flag = "_project_save_error"
    try:
        snapshot = project_for_storage(project, cfg.storage.backend)
        encoded = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        dirty = hashlib.sha256(encoded.encode("utf-8")).hexdigest() != st.session_state.get(
            "_saved_project_fingerprint"
        )
        _retry_failed_loads(store, owner, cfg)
        if dirty:
            project_saved = False
            previous_updated_at = snapshot.get("updated_at")
            project.updated_at = datetime.now(UTC).isoformat()
            try:
                if isinstance(previous_updated_at, str):
                    encoded = encoded.replace(
                        '"updated_at":' + json.dumps(previous_updated_at, ensure_ascii=False),
                        '"updated_at":' + json.dumps(project.updated_at, ensure_ascii=False),
                        1,
                    )
                snapshot["updated_at"] = project.updated_at
                result = _save_project_snapshot(
                    store, owner, project, cfg, snapshot=snapshot, encoded=encoded
                )
            except StoreError as exc:
                st.session_state["_last_project_size"] = exc.used_bytes or st.session_state.get(
                    "_last_project_size", 0
                )
                raise
            st.session_state["_saved_project_fingerprint"] = result.fingerprint
            project_saved = True
            st.session_state.pop("_project_save_error", None)
            st.session_state.pop("_project_list", None)
        prefs = {
            "ui_language": st.session_state.get("ui_language", "en"),
            "guide_hint_hidden": bool(st.session_state.get("guide_hint_hidden", False)),
        }
        if "prefs" not in st.session_state.get("_state_load_errors", set()) and _fingerprint(
            prefs
        ) != st.session_state.get("_saved_prefs_fingerprint"):
            error_flag = "_prefs_save_error"
            store.save_state(owner, "prefs", prefs)
            st.session_state["_saved_prefs_fingerprint"] = _fingerprint(prefs)
            st.session_state.pop("_prefs_save_error", None)
        from mentor.storage.caches import encode_caches

        caches = encode_caches({k: st.session_state.get(k, {}) for k in _caps(cfg)}, _caps(cfg))
        if "llm_caches" not in st.session_state.get("_state_load_errors", set()) and _fingerprint(
            caches
        ) != st.session_state.get("_saved_llm_fingerprint"):
            error_flag = "_cache_save_error"
            store.save_state(owner, "llm_caches", caches)
            st.session_state["_saved_llm_fingerprint"] = _fingerprint(caches)
            st.session_state.pop("_cache_save_error", None)
        progress_keys = (
            "gym_daily_done",
            "gym_daily_date",
            "gym_issue_counts",
            "gym_new_cards_seen",
            "gym_new_cards_date",
        )
        progress = {k: st.session_state[k] for k in progress_keys if k in st.session_state}
        if "gym_progress" not in st.session_state.get("_state_load_errors", set()) and _fingerprint(
            progress
        ) != st.session_state.get("_saved_gym_progress_fingerprint"):
            error_flag = "_gym_save_error"
            store.save_state(owner, "gym_progress", progress)
            st.session_state["_saved_gym_progress_fingerprint"] = _fingerprint(progress)
            st.session_state.pop("_gym_save_error", None)
        _flush_practice(store, owner, cfg)
    except StoreError as exc:
        if exc.kind == "taken_over":
            _record_store_error(exc)
            return False
        st.session_state["save_error"] = exc.kind
        st.session_state[error_flag] = exc.kind
        _sync_load_error_visibility()
        return project_saved
    errors = [
        st.session_state.get(k)
        for k in (
            "_project_save_error",
            "_prefs_save_error",
            "_cache_save_error",
            "_gym_save_error",
            "_attempt_save_error",
            "_srs_save_error",
            "_weak_save_error",
        )
        if st.session_state.get(k)
    ]
    unresolved_loads = st.session_state.get("_state_load_errors", set())
    st.session_state["_storage_error"] = bool(unresolved_loads)
    if unresolved_loads:
        st.session_state["save_error"] = "unavailable"
    elif errors:
        st.session_state["save_error"] = errors[0]
    else:
        st.session_state.pop("save_error", None)
    return project_saved


def _recover_account_state(store, owner, cfg):
    """Merge account data on recovery before any local state can overwrite it."""
    if st.session_state.get("_account_state_recovered"):
        return
    failed = set(st.session_state.get("_state_load_errors", set()))
    for name in ("srs_state", "gym_weak", "gym_progress", "attempts", "prefs", "llm_caches"):
        try:
            _recover_piece(store, owner, cfg, name)
            failed.discard(name)
        except StoreError:
            failed.add(name)
    st.session_state["_state_load_errors"] = failed
    st.session_state["_account_state_recovered"] = True


def _sync_load_error_visibility():
    unresolved = st.session_state.get("_state_load_errors", set())
    st.session_state["_storage_error"] = bool(unresolved)
    if unresolved:
        st.session_state["save_error"] = "unavailable"


def _recover_piece(store, owner, cfg, name):
    if name in {"srs_state", "gym_weak"}:
        key = name
        raw = store.load_state(owner, name)
        stored = (_valid_srs_state if name == "srs_state" else _valid_weak_state)(raw)
        st.session_state[f"_{key}_fingerprint"] = _fingerprint(stored)
        merged = dict(stored)
        session = st.session_state.get(key, {})
        if isinstance(session, dict):
            merged.update(session)
        st.session_state[key] = merged
    elif name == "gym_progress":
        stored = clean_gym_progress(store.load_state(owner, name))
        session = clean_gym_progress(
            {key: st.session_state[key] for key in (
                "gym_daily_done", "gym_daily_date", "gym_issue_counts",
                "gym_new_cards_seen", "gym_new_cards_date",
            ) if key in st.session_state}
        )
        st.session_state["_saved_gym_progress_fingerprint"] = _fingerprint(stored)
        for key, value in {**stored, **session}.items():
            st.session_state.setdefault(key, value)
    elif name == "attempts":
        stored = store.attempts(owner)
        current = st.session_state.get("gym_attempts", [])
        known = {row.get("attempt_id") for row in stored}
        st.session_state["gym_attempts"] = stored + [
            row for row in current if row.get("attempt_id") not in known
        ]
        st.session_state["_saved_attempt_ids"] = known
    elif name == "prefs":
        prefs = clean_prefs(store.load_state(owner, name))
        for key, value in prefs.items():
            st.session_state.setdefault(key, value)
        st.session_state["_saved_prefs_fingerprint"] = _fingerprint(prefs)
    elif name == "llm_caches":
        from mentor.storage.caches import decode_caches, encode_caches

        stored_caches = decode_caches(store.load_state(owner, name), _caps(cfg))
        st.session_state["_saved_llm_fingerprint"] = _fingerprint(
            encode_caches(stored_caches, _caps(cfg))
        )
        for key, stored_cache in stored_caches.items():
            session_cache = st.session_state.get(key)
            if isinstance(session_cache, dict):
                stored_cache.update(session_cache)
            st.session_state[key] = stored_cache


def _retry_failed_loads(store, owner, cfg):
    failed = set(st.session_state.get("_state_load_errors", set()))
    if not failed:
        return
    now = datetime.now(UTC).timestamp()
    retry_at = st.session_state.setdefault("_state_load_retry_at", {})
    for name in tuple(failed):
        if now - retry_at.get(name, 0) < 30:
            continue
        retry_at[name] = now
        try:
            _recover_piece(store, owner, cfg, name)
            failed.discard(name)
        except StoreError:
            continue
    st.session_state["_state_load_errors"] = failed
    _sync_load_error_visibility()


def persist_now() -> None:
    """Best-effort save for fragment reruns, which do not execute app.py's finally block."""
    cfg = st.session_state.get("_app_config")
    if cfg is not None:
        try:
            autosave(cfg)
        except StoreError as error:
            if error.kind == "taken_over":
                _record_store_error(error)
                return
            st.session_state["save_error"] = error.kind
        except Exception:
            st.session_state["save_error"] = "unavailable"


def run_persisted_fragment(body, *args, **kwargs):
    """Run a fragment body and flush even when its action reruns, stops, or errors."""
    try:
        st.session_state["_authorization_execution_id"] = uuid4().hex
        cfg = st.session_state.get("_app_config")
        hosted = getattr(getattr(cfg, "deploy", None), "mode", "local") == "hosted"
        if cfg is not None and hosted and not _authorize_hosted(cfg):
            return None
        return body(*args, **kwargs)
    finally:
        persist_now()


def _session_store(store, cfg):
    if store is None or not _hosted(cfg):
        return store
    from mentor.storage.fenced import FencedStore

    email = st.session_state.get("_hosted_email")
    session_id = st.session_state.get("_hosted_session_id")
    if not email or not session_id:
        return None
    if isinstance(store, FencedStore) and store._fence == (email, session_id):
        return store
    return FencedStore(store, email, session_id)


def _acquire_store(cfg):
    store = st.session_state.get("_project_store")
    if store is None:
        store = st.session_state.get("_hosted_raw_store") if _hosted(cfg) else None
        if store is None:
            now = datetime.now(UTC).timestamp()
            if now - st.session_state.get("_stores_retry_at", 0) < 30:
                return None
            st.session_state["_stores_retry_at"] = now
            raw, _ = get_stores(cfg)
            if raw is None:
                return None
            store = raw
        if _hosted(cfg):
            st.session_state["_hosted_raw_store"] = store._store if hasattr(store, "_store") else store
    store = _session_store(store, cfg)
    if store is not None:
        st.session_state["_project_store"] = store
    return store


def _authorize_hosted(cfg):
    from mentor.hosted.authorization import authorize

    decision = authorize(cfg)
    if decision.status == "ok":
        return True
    if decision.status in {"taken_over", "signed_out"}:
        st.session_state["_session_taken_over"] = True
    else:
        st.session_state["_session_authorization_blocked"] = decision.status
    return False


def _record_store_error(error):
    if error.kind == "taken_over":
        st.session_state["_session_taken_over"] = True
        return
    st.session_state["save_error"] = error.kind


def activate_project(project: Project, *, saved: bool) -> None:
    cfg = st.session_state.get("_app_config")
    for key in list(st.session_state):
        if key not in PROJECT_SWITCH_KEEP_KEYS:
            del st.session_state[key]
    st.session_state.project = project
    snapshot = project_for_storage(project, cfg.storage.backend)
    st.session_state["_saved_project_fingerprint"] = _fingerprint(snapshot) if saved else ""
    project_error = st.session_state.pop("_project_save_error", None)
    if project_error and st.session_state.get("save_error") == project_error:
        st.session_state.pop("save_error", None)
    st.session_state.pop("_last_project_size", None)
    st.session_state.pop("_project_max_size", None)
    st.session_state.pop("_project_list", None)


def switch_project(project_id: str) -> bool:
    cfg = st.session_state["_app_config"]
    if not autosave(cfg):
        return False
    store = st.session_state.get("_project_store")
    if store is None:
        return False
    try:
        project, _ = store.load_project(st.session_state["_storage_owner"], project_id)
    except StoreError as exc:
        st.session_state["save_error"] = exc.kind
        return False
    activate_project(project, saved=True)
    return True
