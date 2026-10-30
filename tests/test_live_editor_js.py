import shutil
import subprocess
from pathlib import Path

import pytest


def test_live_editor_javascript_helpers():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([node, "--test", "tests/js"], cwd=root,
                            capture_output=True, text=True, check=False)
    # This Node 22 build treats the directory argument as a file; pass its test files explicitly.
    if result.returncode and "Cannot find module" in result.stdout + result.stderr:
        result = subprocess.run(
            [node, "--test", *map(str, Path("tests/js").glob("*.test.mjs"))],
            cwd=root, capture_output=True, text=True, check=False,
        )
    assert result.returncode == 0, result.stdout + result.stderr
