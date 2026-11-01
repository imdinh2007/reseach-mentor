import ast
import inspect
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("module_name", "body_name", "public_name"),
    [
        ("mentor.ui.assistant_panel", "_render_assistant_card_body", "render_assistant_card"),
        ("mentor.ui.references", "_render_references_card_body", "render_references_card"),
    ],
)
def test_persisted_data_fragments_flush_in_finally(monkeypatch, module_name, body_name, public_name):
    import importlib

    from mentor.ui import persistence

    module = importlib.import_module(module_name)
    calls = []

    def fail(*_args):
        raise RuntimeError("fragment failed after mutating project")

    monkeypatch.setattr(module, body_name, fail)
    monkeypatch.setattr(persistence, "persist_now", lambda: calls.append("save"))
    # The shared helper is the fragment's actual finally boundary; invoke it without Streamlit runtime.
    rendered = persistence.run_persisted_fragment
    with pytest.raises(RuntimeError):
        rendered(getattr(module, body_name), None, None)
    assert calls == ["save"]
    assert "run_persisted_fragment" in inspect.getsource(getattr(module, public_name))


def test_app_run_is_wrapped_in_autosave_finally_for_control_flow_reruns():
    tree = ast.parse((Path(__file__).parents[1] / "app.py").read_text())
    assert any(
        isinstance(node, ast.Try)
        and any(
            isinstance(child, ast.Expr)
            and isinstance(child.value, ast.Call)
            and isinstance(child.value.func, ast.Name)
            and child.value.func.id == "autosave"
            for child in node.finalbody
        )
        and any(
            isinstance(child, ast.Expr)
            and isinstance(child.value, ast.Call)
            and isinstance(child.value.func, ast.Attribute)
            and child.value.func.attr == "run"
            for child in node.body
        )
        for node in ast.walk(tree)
    )
