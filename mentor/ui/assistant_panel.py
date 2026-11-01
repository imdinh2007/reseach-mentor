"""Writing assistant card with explicit, cached paragraph checks."""

import hashlib
from contextlib import nullcontext
from dataclasses import asdict
from html import escape

import streamlit as st

from mentor.config import AppConfig, MissingAPIKeyError, api_key_env_for, has_api_key
from mentor.i18n import current_language, t
from mentor.llm.client import LLMError
from mentor.models import Project
from mentor.ui.cards import render_heading
from mentor.ui.live_editor import render_live_editor
from mentor.ui.llm_session import get_session_client
from mentor.writing.assistant import (
    CheckError,
    Suggestion,
    apply_suggestion,
    check_paragraph,
    rebase_suggestions_after_apply,
)


def _sync_text(widget_key: str) -> None:
    st.session_state["assistant-text"] = st.session_state.get(widget_key, "")


def set_assistant_text(value: str) -> None:
    """Keep the canonical paragraph and current translated widget in step."""
    st.session_state["assistant-text"] = value
    st.session_state[f"assistant-text-{current_language()}"] = value
    st.session_state["assistant_text_rev"] = st.session_state.get("assistant_text_rev", 0) + 1


def _sync_live(widget_key: str) -> None:
    enabled = bool(st.session_state.get(widget_key, True))
    was_enabled = st.session_state.get("assistant_live", True)
    st.session_state.assistant_live = enabled
    if enabled and not was_enabled:
        st.session_state["assistant_text_rev"] = st.session_state.get("assistant_text_rev", 0) + 1


def _sync_kinds(widget_key: str, labels: dict[str, str]) -> None:
    selected = st.session_state.get(widget_key, [])
    st.session_state.assistant_kinds = [kind for kind, label in labels.items() if label in selected]


def _apply(index: int) -> None:
    result = st.session_state.get("assistant_result")
    if not result:
        return
    suggestions = [Suggestion(**item) for item in result["suggestions"]]
    changed = apply_suggestion(st.session_state.get("assistant-text", ""), suggestions[index])
    if changed is None:
        st.session_state["assistant_not_found"] = index
        return
    rebased, invalidated = rebase_suggestions_after_apply(
        suggestions,
        index,
        applied_indices={i for i, applied in enumerate(result["applied"]) if applied},
        dismissed_indices={i for i, dismissed in enumerate(result["dismissed"]) if dismissed},
    )
    result["suggestions"] = [asdict(item) for item in rebased]
    for invalid_index in invalidated:
        result["dismissed"][invalid_index] = True
    set_assistant_text(changed)
    result["applied"][index] = True
    result["text_sha"] = hashlib.sha256(changed.encode()).hexdigest()
    st.session_state.assistant_not_found = None


def _dismiss(index: int) -> None:
    st.session_state.assistant_result["dismissed"][index] = True


def _check(text: str, kinds: list[str], cfg: AppConfig) -> None:
    try:
        client = get_session_client(cfg)
        provider = st.session_state.get("llm_provider", cfg.llm.provider)
        result = check_paragraph(
            client,
            text,
            kinds,
            cfg,
            cache=st.session_state.setdefault("assistant_cache", {}),
            cache_scope=f"{provider}:{cfg.anthropic.model if provider == 'anthropic' else cfg.llm.model}",
        )
        st.session_state.assistant_result = {
            "text_sha": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "suggestions": [asdict(item) for item in result.suggestions],
            "dropped": result.dropped,
            "applied": [False] * len(result.suggestions),
            "dismissed": [False] * len(result.suggestions),
        }
        st.session_state.assistant_error = None
        st.session_state.assistant_not_found = None
    except (CheckError, MissingAPIKeyError, LLMError) as error:
        st.session_state.assistant_error = {"key": error.message_key, "params": error.params}


def _render_assistant_card_body(project: Project, cfg: AppConfig) -> None:
    """Render paragraph entry, local state, and explicit check controls."""
    lang = current_language()
    widget_key = f"assistant-text-{lang}"
    st.session_state.setdefault("assistant-text", "")
    st.session_state[widget_key] = st.session_state["assistant-text"]
    st.session_state.setdefault("assistant_live", True)
    st.session_state.setdefault("assistant_kinds", list(("grammar", "tone", "clarity")))
    kinds_key = f"assistant-kinds-{lang}"
    labels = {kind: t(f"assistant.kind.{kind}") for kind in ("grammar", "tone", "clarity")}
    st.session_state[kinds_key] = [
        labels[kind] for kind in st.session_state.assistant_kinds if kind in labels
    ]
    st.session_state.setdefault("assistant_error", None)
    pending = st.session_state.get("chat_pending") is not None
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    key_available = has_api_key(cfg, provider)

    with st.container(key="card-assistant"):
        render_heading("edit_note", t("card.assistant.title"))
        live_key = f"assistant-live-{lang}"
        st.session_state[live_key] = st.session_state.assistant_live
        st.toggle(t("live.toggle"), key=live_key, on_change=_sync_live, args=(live_key,))
        if st.session_state.assistant_live:
            provider = st.session_state.get("llm_provider", cfg.llm.provider)
            model = cfg.anthropic.model if provider == "anthropic" else cfg.llm.model
            render_live_editor(project, cfg, f"{provider}:{model}")
            st.caption(t("live.caption", seconds=str(cfg.assistant.live_check_seconds)))
        else:
            st.text_area(
                t("assistant.paragraph_label"),
                key=widget_key,
                height=180,
                max_chars=cfg.assistant.max_paragraph_chars,
                placeholder=t("assistant.placeholder"),
                on_change=_sync_text,
                args=(widget_key,),
            )
        text = st.session_state.get("assistant-text", "")
        st.caption(t("assistant.char_count", n=str(len(text)), limit=str(cfg.assistant.max_paragraph_chars)))
        selected_labels = st.pills(
            t("assistant.checks"),
            list(labels.values()),
            selection_mode="multi",
            key=kinds_key,
            label_visibility="collapsed",
            on_change=_sync_kinds,
            args=(kinds_key, labels),
        )
        selected = [kind for kind, label in labels.items() if label in selected_labels]
        st.session_state.assistant_kinds = selected
        if not key_available:
            env_name = api_key_env_for(cfg, provider)
            st.markdown(
                f'<div class="mentor-muted mentor-key-hint">'
                f"{escape(t('assistant.key_hint', env_name=env_name))}</div>",
                unsafe_allow_html=True,
            )
        clicked = st.button(
            t("assistant.check"),
            key="assistant-check",
            type="primary",
            disabled=not key_available or not text.strip() or not selected or pending,
        )
        if clicked:
            with st.spinner(t("assistant.checking")):
                _check(text, selected, cfg)
        if error := st.session_state.assistant_error:
            st.error(t(error["key"], **error["params"]))
        result = st.session_state.get("assistant_result")
        if result:
            digest = hashlib.sha256(text.encode()).hexdigest()
            if result["text_sha"] == digest:
                suggestions = result["suggestions"]
                visible = [i for i, item in enumerate(suggestions) if not result["dismissed"][i]]
                if not suggestions:
                    st.markdown(
                        f'<div class="mentor-muted">{escape(t("assistant.none"))}</div>',
                        unsafe_allow_html=True,
                    )
                results = (
                    st.container(height=420, key="assistant-results") if len(visible) > 2 else nullcontext()
                )
                with results:
                    for index in visible:
                        item = suggestions[index]
                        with st.container(key=f"assistant-item-{index}"):
                            kind_label = escape(labels.get(item["kind"], item["kind"]))
                            st.markdown(
                                f'<span class="mentor-chip-{item["kind"]}">{kind_label}</span>'
                                f'<div class="mentor-suggestion"><del>{escape(item["original"])}</del> → '
                                f"<strong>{escape(item['fix'])}</strong></div>"
                                f'<div class="mentor-suggestion-reason">{escape(item["reason"])}</div>',
                                unsafe_allow_html=True,
                            )
                            if result["applied"][index]:
                                st.caption(t("assistant.applied"))
                            else:
                                with st.container(
                                    horizontal=True,
                                    wrap=False,
                                    gap="small",
                                    key=f"assistant-actions-{index}",
                                ):
                                    st.button(
                                        t("assistant.apply"),
                                        key=f"assistant-apply-{index}",
                                        on_click=_apply,
                                        args=(index,),
                                        disabled=st.session_state.get("assistant_not_found") == index,
                                    )
                                    st.button(
                                        t("assistant.dismiss"),
                                        key=f"assistant-dismiss-{index}",
                                        on_click=_dismiss,
                                        args=(index,),
                                    )
                            if st.session_state.get("assistant_not_found") == index:
                                st.caption(t("assistant.not_found"))
                if result["dropped"]:
                    st.caption(t("assistant.skipped", n=str(result["dropped"])))


@st.fragment
def render_assistant_card(project: Project, cfg: AppConfig) -> None:
    from mentor.ui.persistence import run_persisted_fragment

    run_persisted_fragment(_render_assistant_card_body, project, cfg)
