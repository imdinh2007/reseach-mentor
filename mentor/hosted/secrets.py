"""Safe access to Streamlit secrets used by hosted mode."""

from __future__ import annotations

import streamlit as st


def secret_section(name: str, source=None) -> dict:
    """Return one secrets section, including when secrets are not configured."""
    try:
        value = (source or st).secrets.get(name, {})
        return dict(value) if hasattr(value, "items") else {}
    except Exception:
        return {}
