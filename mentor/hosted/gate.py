"""Hosted sign-in and account gate. No project UI runs before this passes."""

import json

import streamlit as st

from mentor.hosted.access import expiry_label
from mentor.hosted.identity import current_identity, current_session_id, user_agent_info
from mentor.hosted.secrets import secret_section
from mentor.i18n import t


def hosted_gate(cfg) -> dict | None:
    if cfg.deploy.mode != "hosted":
        return None
    from mentor.hosted.authorization import authorize

    st.session_state.setdefault("ui_language", "en")
    identity = current_identity()
    if identity is None:
        from mentor.ui.welcome import render_welcome

        auth = secret_section("auth")
        render_welcome(bool(auth), auth.get("redirect_uri") if auth else None)
        st.stop()

    if st.session_state.get("_hosted_email") not in {None, identity.email}:
        language = st.session_state.get("ui_language", "en")
        for key in list(st.session_state):
            del st.session_state[key]
        st.session_state.update({"ui_language": language, "_app_config": cfg})
    st.session_state["_hosted_candidate_email"] = identity.email
    st.session_state["_hosted_candidate_name"] = identity.name
    st.session_state["_hosted_candidate_iat"] = identity.login_iat
    st.session_state["_hosted_session_id"] = current_session_id()
    st.session_state["_hosted_device_info"] = user_agent_info()

    result = authorize(cfg)
    if result.status == "unavailable":
        with st.container(key="hosted-card"):
            st.title(t("hosted.unavailable"))
        st.stop()
    if result.status == "access":
        with st.container(key="hosted-card"):
            st.title(t("hosted.access_title"))
            st.text(result.email)
            message = (
                t(
                    "hosted.expired",
                    date=expiry_label(result.row.get("expires_at") if result.row else None),
                )
                if result.reason == "expired"
                else t(f"hosted.{result.reason}")
            )
            st.write(message)
            if st.button(t("hosted.sign_out"), key="hosted-access-signout"):
                st.logout()
        st.stop()
    if result.status == "maintenance":
        with st.container(key="hosted-card"):
            st.title(t("hosted.maintenance_title"))
            st.text(result.message)
            if st.button(t("hosted.sign_out"), key="hosted-maintenance-signout"):
                st.logout()
        st.stop()
    if result.status == "taken_over":
        with st.container(key="hosted-card"):
            st.title(t("hosted.taken_over"))
            if st.button(t("hosted.use_here"), key="hosted-use-here"):
                st.logout()
        st.stop()
    if result.status == "signed_out":
        with st.container(key="hosted-card"):
            st.title(t("hosted.signed_out"))
            if st.button(t("hosted.sign_in"), key="hosted-signedout-login"):
                st.logout()
        st.stop()
    return result.row

def _setting(accounts, name, default):

    row = accounts.get_setting(name)
    if not row:
        return default
    try:
        value = json.loads(row["value_json"])
        return value if isinstance(value, dict) else default
    except (ValueError, TypeError):
        return default
