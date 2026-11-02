"""Single owner identity hook for local and authenticated hosted sessions."""


def current_owner() -> str:
    import streamlit as st

    cfg = st.session_state.get("_app_config")
    if cfg is None or cfg.deploy.mode == "local":
        return "local"
    email = st.session_state.get("_hosted_email")
    if not isinstance(email, str) or not email:
        raise RuntimeError("Hosted owner requested before the access gate")
    return email
