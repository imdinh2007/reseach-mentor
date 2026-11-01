"""Session-backed practice history contract, ready for persistent stage-7 stores."""

from __future__ import annotations

from typing import Protocol

import streamlit as st


class PracticeStore(Protocol):
    def add_attempt(self, attempt: dict) -> None: ...

    def attempts(self) -> list[dict]: ...

    def load_state(self, name: str) -> dict: ...

    def save_state(self, name: str, value: dict) -> None: ...


class SessionPracticeStore:
    """Store compact attempts and SRS/weak-word state in the current browser session."""

    def add_attempt(self, attempt: dict) -> None:
        st.session_state.setdefault("gym_attempts", []).append(dict(attempt))

    def attempts(self) -> list[dict]:
        return list(st.session_state.setdefault("gym_attempts", []))

    def load_state(self, name: str) -> dict:
        if name not in {"srs_state", "gym_weak"}:
            raise KeyError(name)
        return st.session_state.setdefault(name, {})

    def save_state(self, name: str, value: dict) -> None:
        if name not in {"srs_state", "gym_weak"}:
            raise KeyError(name)
        st.session_state[name] = value


def practice_store():
    """Practice changes stay in session until the normal autosave flush."""
    return SessionPracticeStore()
