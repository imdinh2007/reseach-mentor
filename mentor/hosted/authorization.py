"""Shared, non-rendering authorization for full runs, fragments, and LLM calls."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

import streamlit as st

from mentor.hosted.access import decide_access, decide_session
from mentor.hosted.accounts import AccountStore
from mentor.hosted.secrets import secret_section
from mentor.storage.backend import StoreError


@dataclass(frozen=True)
class Decision:
    status: str
    email: str = ""
    row: dict | None = None
    reason: str = ""
    message: str = ""


def authorize(cfg, *, fresh: bool = False) -> Decision:
    """Refresh account policy on schedule and check this browser session every time."""
    if cfg.deploy.mode != "hosted":
        return Decision("ok", "local")
    execution_id = st.session_state.get("_authorization_execution_id")
    if not fresh and execution_id:
        cached_result = st.session_state.get("_authorization_result")
        if (
            isinstance(cached_result, tuple)
            and cached_result[0] == execution_id
            and isinstance(cached_result[1], Decision)
        ):
            return cached_result[1]
    email = st.session_state.get("_hosted_candidate_email") or st.session_state.get("_hosted_email", "")
    session_id = st.session_state.get("_hosted_session_id", "")
    login_iat = int(st.session_state.get("_hosted_candidate_iat", 0) or 0)
    if not email or not session_id:
        return _remember(Decision("signed_out", email), execution_id, fresh)
    try:
        store = _account_store(cfg)
        if store is None:
            return _remember(Decision("unavailable", email), execution_id, fresh)
        admins = [str(value).strip().lower() for value in secret_section("admin").get("emails", [])]
        now = datetime.now(UTC)
        cached_row = st.session_state.get("_hosted_cached_row")
        checked = float(st.session_state.get("_hosted_access_checked_at", 0) or 0)
        cached = (
            not fresh and cfg.deploy.access_recheck_seconds > 0
            and now.timestamp() - checked < cfg.deploy.access_recheck_seconds
            and isinstance(cached_row, dict)
            and cached_row.get("email") == email
        )
        database_row, session = store.get_authorization_state(email)
        row = dict(cached_row) if cached and isinstance(cached_row, dict) else database_row
        if row is not None and database_row is not None:
            # The access row follows its TTL; the session revocation cutoff is always fresh.
            row["sessions_revoked_before"] = database_row["sessions_revoked_before"]
        if email in admins and not cached:
            row = store.repair_bootstrap_admin(
                email,
                name=st.session_state.get("_hosted_candidate_name", ""),
                default_key_policy=cfg.deploy.default_key_policy,
                default_quota=cfg.deploy.default_monthly_token_quota,
            )
            row, session = store.get_authorization_state(email)
        access = decide_access(row, email, admins, now.date())
        if access != "allowed":
            return _remember(Decision("access", email, row, access), execution_id, fresh)
        if not cached:
            defaults = _setting(store, "defaults", {
                "key_policy": cfg.deploy.default_key_policy,
                "monthly_token_quota": cfg.deploy.default_monthly_token_quota,
            })
            if store.get_setting("defaults") is None:
                store.set_setting("defaults", json.dumps(defaults))
            settings = {"maintenance": _setting(store, "maintenance", {"on": False, "message": ""})}
            st.session_state["_hosted_cached_row"] = row
            st.session_state["_hosted_cached_settings"] = settings
            st.session_state["_hosted_access_checked_at"] = now.timestamp()
        else:
            settings = st.session_state.get("_hosted_cached_settings", {})
        maintenance = settings.get("maintenance") or {"on": False, "message": ""}
        if maintenance.get("on") and row["role"] != "admin":
            return _remember(
                Decision("maintenance", email, row, message=str(maintenance.get("message", ""))),
                execution_id,
                fresh,
            )

        previous_policy = st.session_state.get("_hosted_key_policy")
        st.session_state.update({
            "_hosted_email": email,
            "_hosted_role": row["role"],
            "_hosted_key_policy": row["key_policy"],
            "_hosted_quota": row["monthly_token_quota"],
        })
        if previous_policy is not None and previous_policy != row["key_policy"]:
            st.session_state["_session_key_revision"] = st.session_state.get("_session_key_revision", 0) + 1

        cutoff = int(row.get("sessions_revoked_before", 0))
        decision = decide_session(
            session,
            session_id,
            login_iat,
            bool(st.session_state.get("_session_claimed")),
            cutoff,
        )
        if decision == "signed_out":
            return _remember(Decision("signed_out", email, row), execution_id, fresh)
        if decision == "taken_over":
            return _remember(Decision("taken_over", email, row), execution_id, fresh)
        if decision == "claim":
            label, ua_hash = st.session_state.get("_hosted_device_info", ("Browser · Device", ""))
            if not store.claim_session(email, session_id, login_iat, label, ua_hash):
                return _remember(Decision("taken_over", email, row), execution_id, fresh)
            st.session_state["_session_claimed"] = True
        elif decision == "ok":
            last = _parse_last_seen(session.get("last_seen")) if session else None
            if last is None or (now - last).total_seconds() >= cfg.deploy.session_touch_seconds:
                store.touch_session(email, session_id)
        st.session_state.pop("_session_taken_over", None)
        result = Decision("ok", email, row)
        return _remember(result, execution_id, fresh)
    except StoreError:
        return _remember(Decision("unavailable", email), execution_id, fresh)


def _remember(result: Decision, execution_id, fresh: bool) -> Decision:
    if execution_id and not fresh:
        st.session_state["_authorization_result"] = (execution_id, result)
    return result


def _parse_last_seen(value):
    """Return an aware timestamp; malformed stored values are treated as stale."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _account_store(cfg):
    from mentor.ui.persistence import get_stores

    # Retry the store factory before using a session's old engine after an outage.
    raw, _ = get_stores(cfg)
    if raw is not None:
        engine = getattr(raw, "engine", None)
        if engine is not None:
            st.session_state["_hosted_raw_store"] = raw
            return AccountStore(engine)
    current = st.session_state.get("_project_store")
    engine = getattr(current, "engine", None)
    if engine is None:
        raw = st.session_state.get("_hosted_raw_store")
        engine = getattr(raw, "engine", None)
    return AccountStore(engine) if engine is not None else None


def _setting(store, name, fallback):
    row = store.get_setting(name)
    if not row:
        return fallback
    try:
        value = json.loads(row["value_json"])
    except (TypeError, ValueError):
        return fallback
    return value if isinstance(value, dict) else fallback
