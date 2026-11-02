"""Streamlit identity, session, and short browser label helpers."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import streamlit as st


@dataclass(frozen=True)
class Identity:
    email: str
    name: str
    login_iat: int


def current_identity() -> Identity | None:
    user = st.user
    if not getattr(user, "is_logged_in", False):
        return None
    email = str(getattr(user, "email", "") or "").strip().lower()
    if not email or getattr(user, "email_verified", None) is False:
        return None
    try:
        iat = int(getattr(user, "iat", 0) or 0)
    except (TypeError, ValueError):
        iat = 0
    return Identity(email, str(getattr(user, "name", "") or ""), iat)


def current_session_id() -> str:
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    context = get_script_run_ctx()
    return str(getattr(context, "session_id", "") or "")


def user_agent_info() -> tuple[str, str]:
    ua = str(st.context.headers.get("User-Agent", ""))
    browser = "Browser"
    os_name = "Device"
    for token, label in (
        ("Edg/", "Edge"),
        ("Chrome/", "Chrome"),
        ("Firefox/", "Firefox"),
        ("Safari/", "Safari"),
    ):
        if token in ua:
            browser = label
            break
    for token, label in (
        ("Windows", "Windows"),
        ("Mac OS", "macOS"),
        ("Android", "Android"),
        ("iPhone", "iOS"),
        ("Linux", "Linux"),
    ):
        if token in ua:
            os_name = label
            break
    return f"{browser} · {os_name}", hashlib.sha256(ua.encode()).hexdigest()[:16]
