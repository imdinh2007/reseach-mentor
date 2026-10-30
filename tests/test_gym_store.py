from mentor.gym.store import SessionPracticeStore


def test_session_store_keeps_only_attempts_and_supported_state(monkeypatch):
    import mentor.gym.store as module

    session = {}
    monkeypatch.setattr(module.st, "session_state", session)
    store = SessionPracticeStore()
    store.add_attempt({"mode": "drill", "item_id": "s001"})
    store.save_state("srs_state", {"u001": {"box": 1}})
    assert store.attempts() == [{"mode": "drill", "item_id": "s001"}]
    assert store.load_state("srs_state")["u001"]["box"] == 1
