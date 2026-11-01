from mentor.ui.gym import _attempt


def test_each_new_attempt_gets_an_independent_id():
    class Store:
        rows = []

        def add_attempt(self, row):
            self.rows.append(row)

    store = Store()
    _attempt(store, "drill", "sentence-1", "contractions", 90, True, [], 0)
    _attempt(store, "drill", "sentence-1", "contractions", 90, True, [], 0)
    first, second = store.rows
    assert first["attempt_id"] != second["attempt_id"]
    assert all(len(row["attempt_id"]) == 32 for row in store.rows)
