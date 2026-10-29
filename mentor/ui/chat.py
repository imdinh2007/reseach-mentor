"""Chat card rendering and the small pieces of send-flow state."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from html import escape
from typing import Any, TypedDict

import streamlit as st

from mentor.config import (
    AppConfig,
    ConfigError,
    MissingAPIKeyError,
    api_key_env_for,
    credential_revision,
    has_api_key,
    load_system_prompt,
)
from mentor.i18n import current_language, t
from mentor.llm import make_client
from mentor.llm.client import LLMError
from mentor.llm.context import build_messages
from mentor.llm.memory import (
    MemoryWriteError,
    needs_reset,
    refresh_memory,
    register_request,
    reset_notice_text,
)
from mentor.models import Message, Project
from mentor.ui.cards import render_heading


class GuardedStream:
    """Keep partial text when the API fails after streaming has begun."""

    def __init__(self, chunks: Iterator[str]):
        self.chunks = chunks
        self.parts: list[str] = []
        self.error: LLMError | None = None

    def __iter__(self) -> Iterator[str]:
        try:
            try:
                for chunk in self.chunks:
                    self.parts.append(chunk)
                    yield chunk
            except LLMError as error:
                self.error = error
        finally:
            close = getattr(self.chunks, "close", None)
            if close is not None:
                close()

    @property
    def text(self) -> str:
        return "".join(self.parts)


class PendingSend(TypedDict):
    text: str | None
    started: bool
    registered: bool
    stream: GuardedStream | None


def _finalize(project: Project, stream: GuardedStream | None, *, interrupted: bool) -> dict | None:
    """Save the stream outcome and return the chat error state, without Streamlit."""
    text = stream.text if stream is not None else ""
    error = stream.error if stream is not None else None
    if text and error is None and not interrupted:
        project.messages.append(Message("assistant", text, project.current_stage_id))
        return None
    if text:
        project.messages.append(
            Message("assistant", text + "\n\n_(reply interrupted)_", project.current_stage_id)
        )
        return (
            {"key": error.message_key, "params": error.params, "retryable": False}
            if error
            else {"key": "error.interrupted", "params": {}, "retryable": False}
        )
    if error is not None:
        return {"key": error.message_key, "params": error.params, "retryable": error.retryable}
    if interrupted and project.messages and project.messages[-1].role == "user":
        return {"key": "error.interrupted_before", "params": {}, "retryable": True}
    return None


def _message_time(created_at: str) -> str | None:
    """Format stored UTC timestamps in the user's local timezone."""
    try:
        parsed = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone().strftime("%d/%m, %H:%M" if current_language() == "vi" else "%b %d, %H:%M")


def _render_message(message: Message, index: int) -> None:
    if message.role == "notice":
        content = t("notice.context_refreshed") if message.content == reset_notice_text() else message.content
        st.markdown(f'<div class="mentor-notice">{escape(content)}</div>', unsafe_allow_html=True)
        return

    role = "user" if message.role == "user" else "assistant"
    with st.container(key=f"chatmsg-{role}-{index}"):
        st.markdown(message.content)
        timestamp = _message_time(message.created_at)
        if timestamp:
            st.markdown(f'<div class="mentor-time">{escape(timestamp)}</div>', unsafe_allow_html=True)


def _get_client(cfg: AppConfig) -> Any | None:
    _drop_stale_owned_client()
    client = st.session_state.get("chat_client")
    if client is not None:
        return client
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    client_revision = credential_revision()
    try:
        client = make_client(cfg, provider)
    except MissingAPIKeyError as error:
        st.session_state.chat_error = {"key": error.message_key, "params": error.params, "retryable": False}
        return None
    st.session_state.chat_client = client
    st.session_state.chat_client_rev = client_revision
    st.session_state.chat_client_owned = True
    return client


def _drop_stale_owned_client() -> None:
    """Discard app-created clients after a key changes in another session."""
    if not st.session_state.get("chat_client_owned"):
        return
    if st.session_state.get("chat_client_rev") == credential_revision():
        return
    st.session_state.pop("chat_client", None)
    st.session_state.pop("chat_client_rev", None)
    st.session_state.pop("chat_client_owned", None)
    error = st.session_state.get("chat_error")
    if error and not error.get("retryable", True):
        st.session_state.chat_error = None


def _run_pending(project: Project, cfg: AppConfig, prompt: str, history) -> None:
    pending: PendingSend = st.session_state.chat_pending
    pending["started"] = True
    client = _get_client(cfg)
    if client is None:
        st.session_state.chat_pending = None
        return

    if pending["text"] is not None:
        if needs_reset(project, cfg):
            try:
                refresh_memory(client, project, cfg)
            except (LLMError, MemoryWriteError):
                st.session_state.chat_warning = {"key": "warning.memory", "params": {}}
        user_message = register_request(project, pending["text"])
        pending["registered"] = True
        with history:
            _render_message(user_message, len(project.messages) - 1)

    guarded = GuardedStream(
        client.stream_chat(build_messages(system_prompt=prompt, project=project, cfg=cfg))
    )
    pending["stream"] = guarded
    with history:
        with st.container(key="chatmsg-assistant-streaming"):
            st.write_stream(guarded)

    st.session_state.chat_pending = None
    # Otherwise a rerun before pending clears could append this reply twice on recovery.
    st.session_state.chat_error = _finalize(project, guarded, interrupted=False)
    st.rerun()


def render_chat_card(project: Project, cfg: AppConfig) -> None:
    """Render complete chat history, safe setup guidance, and the send controls."""
    _drop_stale_owned_client()
    st.session_state.setdefault("chat_error", None)
    st.session_state.setdefault("chat_warning", None)
    pending: PendingSend | None = st.session_state.get("chat_pending")
    if pending is not None and pending["started"]:
        if pending["text"] is not None and not pending["registered"]:
            pending["started"] = False
        else:
            # Clear pending first so a rerun here can't finalize (and append) the same reply twice.
            st.session_state.chat_pending = None
            st.session_state.chat_error = _finalize(project, pending["stream"], interrupted=True)
            pending = None

    with st.container(key="card-chat"):
        render_heading(
            "forum",
            t("card.chat.title"),
            t(
                "chat.counter",
                current=str(project.requests_since_reset),
                limit=str(cfg.memory.reset_every_requests),
            ),
            pill_title=t("chat.counter_help", limit=str(cfg.memory.reset_every_requests)),
        )
        prompt: str | None = st.session_state.get("chat_system_prompt")
        prompt_error = False
        if prompt is None:
            try:
                prompt = load_system_prompt(cfg)
                st.session_state.chat_system_prompt = prompt
            except ConfigError as error:
                st.error(str(error))
                prompt_error = True

        history = st.container(height=460, key="chat-history")
        with history:
            if project.messages:
                for index, message in enumerate(project.messages):
                    _render_message(message, index)
            else:
                st.markdown(
                    f'<div class="mentor-empty">{escape(t("chat.empty"))}</div>',
                    unsafe_allow_html=True,
                )

        provider = st.session_state.get("llm_provider", cfg.llm.provider)
        env_name = api_key_env_for(cfg, provider)
        key_available = has_api_key(cfg, provider)
        if not key_available:
            st.markdown(
                f'<div class="mentor-empty">{t("chat.key_missing", env_name=escape(env_name))}</div>',
                unsafe_allow_html=True,
            )
        if warning := st.session_state.chat_warning:
            st.warning(t(warning["key"], **warning["params"]) if isinstance(warning, dict) else warning)
        if error := st.session_state.chat_error:
            st.error(t(error["key"], **error["params"]) if "key" in error else error["message"])

        # Offer Retry for any unanswered question, unless the error says retrying can't help.
        # Deriving this from the messages means a lost chat_error (rerun mid-save) never strands a question.
        error_state = st.session_state.chat_error
        can_retry = (
            key_available
            and prompt is not None
            and not prompt_error
            and pending is None
            and not (error_state and not error_state["retryable"])
            and bool(project.messages and project.messages[-1].role == "user")
        )
        retry_clicked = can_retry and st.button(t("chat.retry"), key="chat-retry")
        submitted = st.chat_input(
            t("chat.input"),
            key="chat-input",
            disabled=not key_available or prompt_error or pending is not None,
        )

        if retry_clicked:
            st.session_state.chat_error = None
            st.session_state.chat_warning = None
            st.session_state.chat_pending = {
                "text": None,
                "started": False,
                "registered": False,
                "stream": None,
            }
            st.rerun()
        if (
            submitted is not None
            and prompt is not None
            and not prompt_error
            and key_available
            and pending is None
        ):
            text = submitted.strip()
            if text:
                st.session_state.chat_error = None
                st.session_state.chat_warning = None
                st.session_state.chat_pending = {
                    "text": text,
                    "started": False,
                    "registered": False,
                    "stream": None,
                }
                st.rerun()

        if pending is not None and not pending["started"] and prompt is not None and not prompt_error:
            _run_pending(project, cfg, prompt, history)
