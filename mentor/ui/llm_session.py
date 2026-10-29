"""Share the provider client and credential refresh behavior across UI features."""

from collections.abc import Callable
from typing import Any

import streamlit as st

from mentor.config import AppConfig, credential_revision
from mentor.llm import make_client


def drop_stale_owned_client(revision_getter: Callable[[], int] = credential_revision) -> None:
    """Discard an app-created client when saved credentials have changed."""
    if not st.session_state.get("chat_client_owned"):
        return
    if st.session_state.get("chat_client_rev") == revision_getter():
        return
    st.session_state.pop("chat_client", None)
    st.session_state.pop("chat_client_rev", None)
    st.session_state.pop("chat_client_owned", None)
    error = st.session_state.get("chat_error")
    if error and not error.get("retryable", True):
        st.session_state.chat_error = None


def get_session_client(cfg: AppConfig, *, factory=make_client,
                       revision_getter: Callable[[], int] = credential_revision) -> Any:
    """Return the cached client, creating it only when a provider key is available."""
    drop_stale_owned_client(revision_getter)
    client = st.session_state.get("chat_client")
    if client is not None:
        return client
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    revision = revision_getter()
    client = factory(cfg, provider)
    st.session_state.chat_client = client
    st.session_state.chat_client_rev = revision
    st.session_state.chat_client_owned = True
    return client
