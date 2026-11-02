"""Streamlit wrapper for the static, local live-writing editor component."""

from pathlib import Path

import streamlit as st

from mentor.config import AppConfig, MissingAPIKeyError, api_key_env_for, has_api_key
from mentor.i18n import t
from mentor.models import Project
from mentor.ui.llm_session import get_session_client
from mentor.writing.live import LiveMark, LiveSession, compute_marks, handle_live_event

_COMPONENT_DIR = Path(__file__).parent / "components"
_EDITOR = st.components.v2.component(
    "mentor_live_editor", html="", css=(_COMPONENT_DIR / "live_editor.css").read_text(encoding="utf-8"),
    js=(_COMPONENT_DIR / "live_editor.js").read_text(encoding="utf-8"), isolate_styles=False,
)


def _session() -> LiveSession:
    return LiveSession(
        text=st.session_state.get("assistant-text", ""),
        cache=st.session_state.setdefault("live_cache", {}),
        ignored=st.session_state.setdefault("live_ignored", set()),
        ignored_words=st.session_state.setdefault("live_ignored_words", set()),
        last_seq=st.session_state.get("live_last_seq", 0),
        more_pending=st.session_state.get("live_more_pending", False),
        error_key=st.session_state.get("live_error"),
        error_params=st.session_state.get("live_error_params", {}),
        status=st.session_state.get("live_status"),
    )


def _store(state: LiveSession) -> None:
    st.session_state["assistant-text"] = state.text
    st.session_state[f"assistant-text-{st.session_state.get('ui_language', 'en')}"] = state.text
    st.session_state.live_cache = state.cache
    st.session_state.live_ignored = state.ignored
    st.session_state.live_ignored_words = state.ignored_words
    st.session_state.live_last_seq = state.last_seq
    st.session_state.live_more_pending = state.more_pending
    st.session_state.live_error = state.error_key
    st.session_state.live_error_params = state.error_params
    st.session_state.live_status = state.status


def _reset_transient_if_changed(scope: str, rev: int) -> None:
    if st.session_state.get("live_scope") != scope or st.session_state.get("live_text_rev") != rev:
        st.session_state.live_error = None
        st.session_state.live_error_params = {}
        st.session_state.live_status = None
        st.session_state.live_more_pending = False
    st.session_state.live_scope = scope
    st.session_state.live_text_rev = rev


def _event_callback(cfg: AppConfig, project: Project, scope: str) -> None:
    # In Streamlit 1.66, on_event_change is a zero-argument widget callback;
    # the trigger payload is presented at st.session_state[component_key]["event"].
    if cfg.deploy.mode == "hosted":
        from mentor.hosted.authorization import authorize

        if authorize(cfg, fresh=True).status != "ok":
            st.session_state["_session_authorization_blocked"] = True
            return
    component_state = st.session_state.get("assistant-live-editor", {})
    event = component_state.get("event") if isinstance(component_state, dict) else None
    _reset_transient_if_changed(scope, st.session_state.get("assistant_text_rev", 0))
    state = _session()

    def client_factory():
        provider = scope.split(":", 1)[0]
        if not has_api_key(cfg, provider):
            raise MissingAPIKeyError(api_key_env_for(cfg, provider))
        return get_session_client(cfg)

    handle_live_event(
        event, state, client_factory=client_factory, cfg=cfg, scope=scope,
        project=project, chat_pending=st.session_state.get("chat_pending") is not None,
    )
    _store(state)


def _status(marks: list[LiveMark], text: str, cfg: AppConfig, session_state=None) -> str:
    if not text.strip():
        return ""
    state = session_state if session_state is not None else st.session_state
    error = state.get("live_error")
    if error:
        provider = state.get("llm_provider", cfg.llm.provider)
        section = "anthropic" if provider == "anthropic" else "llm"
        params = {"env_name": api_key_env_for(cfg, provider), "config_section": section}
        params.update(state.get("live_error_params") or {})
        message = t(error, **params)
        return t("live.status.paused", error=message)
    status = state.get("live_status")
    if status and status != "spelling_only":
        return t(f"live.status.{status}")
    provider = state.get("llm_provider", cfg.llm.provider)
    if not has_api_key(cfg, provider):
        return t("live.status.spelling_only")
    spelling = sum(mark.kind == "spelling" for mark in marks)
    grammar = len(marks) - spelling
    if marks:
        return t("live.status.counts", spelling=str(spelling), grammar=str(grammar))
    return t("live.status.none")


def render_live_editor(project: Project, cfg: AppConfig, scope: str) -> None:
    """Mount the editor and return component events through its fragment callback."""
    rev = st.session_state.get("assistant_text_rev", 0)
    _reset_transient_if_changed(scope, rev)
    text = st.session_state.get("assistant-text", "")
    marks = compute_marks(text, st.session_state.setdefault("live_cache", {}), scope,
                          ignored=st.session_state.setdefault("live_ignored", set()),
                          ignore_words=frozenset(st.session_state.setdefault("live_ignored_words", set())
                                                 | set(project.spelling_dictionary)), cfg=cfg)
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    model = cfg.anthropic.model if provider == "anthropic" else cfg.llm.model
    status_text = _status(marks, text, cfg)
    labels = {
        key: t(f"live.{key}") for key in
        ("accept", "ignore", "add_word", "no_candidates", "checking", "aria")
    }
    labels.update({
        "kind_spelling": t("live.kind.spelling"), "kind_grammar": t("live.kind.grammar"),
        "kind_punctuation": t("live.kind.punctuation"),
    })
    data = {
        "text": text, "rev": rev,
        "marks": [mark.to_dict() for mark in marks], "max_chars": cfg.assistant.max_paragraph_chars,
        "interval_ms": cfg.assistant.live_check_seconds * 1000,
        "labels": {"placeholder": t("assistant.placeholder"), "aria_label": labels["aria"], **labels},
        "status_text": status_text, "more_pending": st.session_state.get("live_more_pending", False),
        "ack_seq": st.session_state.get("live_last_seq", 0),
        "paused": bool(st.session_state.get("live_error")),
    }
    _EDITOR(key="assistant-live-editor", data=data,
            on_event_change=lambda: _event_callback(cfg, project, f"{provider}:{model}"), height="content")

