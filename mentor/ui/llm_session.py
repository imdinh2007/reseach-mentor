"""Share the provider client and credential refresh behavior across UI features."""

from collections.abc import Callable
from typing import Any

import streamlit as st

from mentor.config import AppConfig, credential_revision
from mentor.llm import make_client
from mentor.llm.client import LLMHostedSessionError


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


def get_session_client(
    cfg: AppConfig, *, factory=make_client, revision_getter: Callable[[], int] = credential_revision
) -> Any:
    """Return the cached client, creating it only when a provider key is available."""
    if cfg.deploy.mode == "hosted":
        if (
            st.session_state.get("_project_store") is None
            or not st.session_state.get("_hosted_email")
            or not st.session_state.get("_hosted_session_id")
        ):
            raise LLMHostedSessionError()
        from mentor.hosted.authorization import authorize
        from mentor.hosted.metering import _raise_decision

        decision = authorize(cfg)
        if decision.status != "ok":
            _raise_decision(decision)
    drop_stale_owned_client(revision_getter)
    stores = st.session_state.get("_project_store") if cfg.deploy.mode == "hosted" else None
    email = st.session_state.get("_hosted_email", "") if cfg.deploy.mode == "hosted" else ""
    session_id = st.session_state.get("_hosted_session_id", "") if cfg.deploy.mode == "hosted" else ""
    if cfg.deploy.mode == "hosted" and (stores is None or not email or not session_id):
        raise LLMHostedSessionError()
    client = st.session_state.get("chat_client")
    if cfg.deploy.mode == "hosted" and client is not None:
        policy = st.session_state.get("_hosted_key_policy", "student")
        session_revision = int(st.session_state.get("_session_key_revision", 0))
        if (
            getattr(client, "key_policy", policy) != policy
            or getattr(client, "key_revision", session_revision) != session_revision
        ):
            st.session_state.pop("chat_client", None)
            st.session_state.pop("chat_client_rev", None)
            st.session_state.pop("chat_client_owned", None)
            client = None
    if client is not None:
        return client
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    revision = revision_getter()
    client = factory(cfg, provider)
    if cfg.deploy.mode == "hosted":
        from mentor.hosted.accounts import AccountStore
        from mentor.hosted.metering import MeteredClient, UsageGuard

        accounts = AccountStore(stores.engine)
        source = st.session_state.get("_hosted_key_policy", "student")
        client = MeteredClient(
            client,
            UsageGuard(cfg, accounts, email, session_id),
            accounts,
            email=email,
            provider=provider,
            key_source=source,
            key_revision=int(st.session_state.get("_session_key_revision", 0)),
        )
    st.session_state.chat_client = client
    st.session_state.chat_client_rev = revision
    st.session_state.chat_client_owned = True
    return client
