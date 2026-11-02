"""Per-browser storage adapter that fences every hosted write by its session."""


class FencedStore:
    def __init__(self, store, email: str, session_id: str):
        self._store = store
        self._fence = (email, session_id)

    def __getattr__(self, name):
        return getattr(self._store, name)

    def save_project(self, owner, project, memory_md):
        return self._write(self._store.save_project, owner, project, memory_md)

    def save_snapshot(self, owner, project_id, meta, data_json, memory_md):
        return self._write(self._store.save_snapshot, owner, project_id, meta, data_json, memory_md)

    def delete_project(self, owner, project_id):
        return self._write(self._store.delete_project, owner, project_id)

    def add_attempt(self, owner, attempt):
        return self._write(self._store.add_attempt, owner, attempt)

    def save_state(self, owner, name, value):
        return self._write(self._store.save_state, owner, name, value)

    def _write(self, method, *args):
        from mentor.storage.backend import StoreError

        try:
            return method(*args, fence=self._fence)
        except StoreError as error:
            if error.kind == "taken_over":
                # A stale browser must stop before it can show a generic save error.
                import streamlit as st

                st.session_state["_session_taken_over"] = True
            raise
