"""Hosted key resolution; provider keys never fall back across policies."""

import streamlit as st

from mentor.hosted.secrets import secret_section


def resolve_key(cfg, provider: str) -> str | None:
    if st.session_state.get("_hosted_key_policy") == "student":
        value = st.session_state.get("_session_api_keys", {}).get(provider)
        return value if isinstance(value, str) and value else None
    if st.session_state.get("_hosted_key_policy") == "owner":
        value = secret_section("llm_keys").get(provider)
        return value if isinstance(value, str) and value else None
    return None
