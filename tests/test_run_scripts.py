"""Check launch scripts with fake Python, pip, uv, and Streamlit commands."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FAKE_PYTHON = '''#!/bin/sh
printf 'python %s\\n' "$*" >> "$RUN_LOG"
case "$*" in
  *load_dotenv*) exec "$REAL_TEST_PYTHON" "$@" ;;
  *print*) echo 3.12.4 ;;
  *sys.version_info*) [ "${FAKE_OLD_PY:-0}" != 1 ] ;;
  *"-m venv"*)
    if [ "${FAKE_VENV_FAIL:-0}" = 1 ]; then mkdir -p .venv; echo partial > .venv/partial-marker; exit 1; fi
    mkdir -p .venv/bin
    cp "$FAKE_PY_TEMPLATE" .venv/bin/python
    cp "$FAKE_STREAMLIT_TEMPLATE" .venv/bin/streamlit
    chmod +x .venv/bin/python .venv/bin/streamlit
    ;;
  *"-m pip --version"*) [ "${FAKE_PIP_MISSING:-0}" != 1 ] ;;
  *"-m pip install"*)
    if [ "${FAKE_PIP_FAIL:-0}" = 1 ]; then exit 7; fi
    ;;
esac
exit $?
'''

FAKE_STREAMLIT = '''#!/bin/sh
printf 'streamlit %s\\n' "$*" >> "$RUN_LOG"
exit "${FAKE_STREAMLIT_EXIT:-0}"
'''

FAKE_UV = '''#!/bin/sh
printf 'uv %s\\n' "$*" >> "$RUN_LOG"
case "$1" in
  venv)
    if [ -e .venv ]; then echo "uv-saw-old-venv" >> "$RUN_LOG"; fi
    if [ "${FAKE_UV_VENV_FAIL:-0}" = 1 ]; then exit 1; fi
    mkdir -p .venv/bin
    cp "$FAKE_PY_TEMPLATE" .venv/bin/python
    cp "$FAKE_STREAMLIT_TEMPLATE" .venv/bin/streamlit
    chmod +x .venv/bin/python .venv/bin/streamlit
    ;;
  pip) [ "${FAKE_UV_PIP_FAIL:-0}" != 1 ] ;;
esac
'''


@pytest.fixture(params=["sh", "dash"] if shutil.which("dash") else ["sh"])
def shell(request):
    return request.param


def fake_exe(folder: Path, name: str, body: str) -> Path:
    path = folder / name
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    return path


def make_repo(tmp_path: Path, *, requirements="demo==1\n", env_text=None, python_path=True):
    tmp_path.mkdir(parents=True, exist_ok=True)
    repo = tmp_path / "repo"
    repo.mkdir()
    shutil.copy(ROOT / "run.sh", repo / "run.sh")
    (repo / "requirements.txt").write_text(requirements, encoding="utf-8")
    if env_text is not None:
        (repo / ".env").write_text(env_text, encoding="utf-8")
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    utility_bin = tmp_path / "system-tools"
    utility_bin.mkdir()
    for name in ("dirname", "cmp", "cp", "rm", "mkdir", "chmod", "sh", "dash", "env"):
        target = shutil.which(name)
        if target:
            (utility_bin / name).symlink_to(target)
    (tmp_path / "fake-python-template").write_text(FAKE_PYTHON, encoding="utf-8")
    (tmp_path / "fake-streamlit-template").write_text(FAKE_STREAMLIT, encoding="utf-8")
    for name in (("python3.14", "python3.13", "python3.12", "python3") if python_path else ()):
        fake_exe(fakebin, name, FAKE_PYTHON)
    fake_exe(fakebin, "uv", FAKE_UV)
    return repo, fakebin, utility_bin


def run_script(repo, fakebin, utility_bin, shell, *, cwd=None, env=None, args=()):
    task_env = {
        "HOME": str(repo.parent / "home"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PATH": f"{fakebin}:{utility_bin}",
        "RUN_LOG": str(repo.parent / "commands.log"),
        "FAKE_PY_TEMPLATE": str(repo.parent / "fake-python-template"),
        "FAKE_STREAMLIT_TEMPLATE": str(repo.parent / "fake-streamlit-template"),
        "REAL_TEST_PYTHON": sys.executable,
    }
    task_env.update(env or {})
    return subprocess.run(
        [shell, str(repo / "run.sh"), *args],
        cwd=cwd or repo,
        env=task_env,
        text=True,
        capture_output=True,
        check=False,
    )


def log_text(repo):
    path = repo.parent / "commands.log"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def test_old_python_and_explicit_old_python_fail_with_clear_message(tmp_path, shell):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    old = fake_exe(tmp_path, "old-python", FAKE_PYTHON)
    result = run_script(repo, fakebin, utility_bin, shell, env={"FAKE_OLD_PY": "1"})
    assert result.returncode != 0
    assert "3.12" in result.stderr

    result = run_script(repo, fakebin, utility_bin, shell, env={"PYTHON": str(old), "FAKE_OLD_PY": "1"})
    assert result.returncode != 0
    assert "PYTHON" in result.stderr and "3.12" in result.stderr


def test_venv_creation_failure_uses_uv_or_explains_python_venv(tmp_path, shell):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    result = run_script(repo, fakebin, utility_bin, shell, env={"FAKE_VENV_FAIL": "1"})
    assert result.returncode == 0
    assert "uv venv --python" in log_text(repo)
    assert "uv-saw-old-venv" not in log_text(repo)
    assert not (repo / ".venv/partial-marker").exists()

    repo, fakebin, utility_bin = make_repo(tmp_path / "without-uv")
    (fakebin / "uv").unlink()
    result = run_script(repo, fakebin, utility_bin, shell, env={"FAKE_VENV_FAIL": "1"})
    assert result.returncode != 0
    assert "python3-venv" in result.stderr


def test_preexisting_venv_without_python_is_refused_and_preserved(tmp_path, shell):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    venv = repo / ".venv"
    venv.mkdir()
    marker = venv / "keep-me"
    marker.write_text("existing environment", encoding="utf-8")
    result = run_script(repo, fakebin, utility_bin, shell, env={"FAKE_VENV_FAIL": "1"})
    assert result.returncode != 0
    assert "Delete .venv and run again" in result.stderr
    assert marker.read_text(encoding="utf-8") == "existing environment"
    assert "-m venv" not in log_text(repo)


def test_old_python_already_in_venv_is_preserved_and_explained(tmp_path, shell):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    venv = repo / ".venv/bin"
    venv.mkdir(parents=True)
    old = fake_exe(
        venv,
        "python",
        '#!/bin/sh\ncase "$*" in *sys.version_info*) exit 1;; esac\nexit 0\n',
    )
    result = run_script(repo, fakebin, utility_bin, shell)
    assert result.returncode != 0
    assert "Delete .venv" in result.stderr and "3.12" in result.stderr
    assert old.exists()


def test_requirements_marker_skips_reinstalls_on_change_and_preserves_failure(tmp_path, shell):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    assert run_script(repo, fakebin, utility_bin, shell).returncode == 0
    assert "pip install -r requirements.txt" in log_text(repo)
    marker = repo / ".venv/.mentor-requirements.txt"
    original = marker.read_text(encoding="utf-8")

    result = run_script(repo, fakebin, utility_bin, shell)
    assert result.returncode == 0 and "Dependencies up to date." in result.stdout
    assert log_text(repo).count("pip install") == 1

    (repo / "requirements.txt").write_text("demo==2\n", encoding="utf-8")
    result = run_script(repo, fakebin, utility_bin, shell)
    assert result.returncode == 0 and log_text(repo).count("pip install") == 2
    edited_marker = marker.read_text(encoding="utf-8")
    (repo / "requirements.txt").write_text("demo==3\n", encoding="utf-8")
    result = run_script(repo, fakebin, utility_bin, shell, env={"FAKE_PIP_FAIL": "1"})
    assert result.returncode != 0
    assert marker.read_text(encoding="utf-8") == edited_marker
    assert edited_marker != original


def test_uv_installs_when_venv_python_has_no_pip(tmp_path, shell):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    result = run_script(repo, fakebin, utility_bin, shell, env={"FAKE_PIP_MISSING": "1"})
    assert result.returncode == 0
    assert "uv pip install --python .venv/bin/python -r requirements.txt" in log_text(repo)


def test_launch_defaults_overrides_invalid_port_and_extra_args(tmp_path, shell):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    result = run_script(repo, fakebin, utility_bin, shell, args=("--server.headless", "true"))
    assert result.returncode == 0
    assert "--server.address 127.0.0.1 --server.port 8501" in log_text(repo)
    assert "--server.headless true" in log_text(repo)

    result = run_script(repo, fakebin, utility_bin, shell, env={"HOST": "0.0.0.0", "PORT": "9000"})
    assert result.returncode == 0
    assert "--server.address 0.0.0.0 --server.port 9000" in log_text(repo)
    assert "other devices on the network" in result.stderr

    result = run_script(repo, fakebin, utility_bin, shell, env={"PORT": "65535"})
    assert result.returncode == 0
    assert "--server.port 65535" in log_text(repo)

    # Leading zeros are rejected consistently in the shell and batch launchers.
    for port in ("0", "65536", "08080", "abc", "9223372036854775808"):
        result = run_script(repo, fakebin, utility_bin, shell, env={"PORT": port})
        assert result.returncode != 0 and "PORT" in result.stderr, port


@pytest.mark.parametrize(
    ("env_text", "env", "hint"),
    [
        (None, {}, True),
        ("# DEEPSEEK_API_KEY=commented-secret\nDEEPSEEK_API_KEY=your-key-here\n", {}, True),
        ("DEEPSEEK_API_KEY=first-secret\nDEEPSEEK_API_KEY=\n", {}, True),
        ("DEEPSEEK_API_KEY=\"\"\n", {}, True),
        (None, {"DEEPSEEK_API_KEY": "secret-env-value"}, False),
        ('export ANTHROPIC_API_KEY="real-env-secret"\n', {}, False),
        ("BASE_KEY=your-key-here\nDEEPSEEK_API_KEY=${BASE_KEY}\n", {"BASE_KEY": "usable"}, False),
        ("DEEPSEEK_API_KEY=real-dotenv-value\n", {"DEEPSEEK_API_KEY": "your-key-here"}, True),
    ],
)
def test_key_hint_is_private_and_only_suppressed_for_configured_keys(tmp_path, shell, env_text, env, hint):
    repo, fakebin, utility_bin = make_repo(tmp_path, env_text=env_text)
    result = run_script(repo, fakebin, utility_bin, shell, env=env)
    assert result.returncode == 0
    assert ("No AI key found" in result.stdout) is hint
    assert "secret-env-value" not in result.stdout + result.stderr
    assert "real-env-secret" not in result.stdout + result.stderr


def test_launch_works_from_another_current_directory(tmp_path, shell):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    other = tmp_path / "elsewhere"
    other.mkdir()
    result = run_script(repo, fakebin, utility_bin, shell, cwd=other)
    assert result.returncode == 0
    assert "streamlit run app.py" in log_text(repo)



def test_controlled_path_only_exposes_fake_python_and_uv(tmp_path):
    repo, fakebin, utility_bin = make_repo(tmp_path)
    controlled_path = f"{fakebin}:{utility_bin}"
    assert shutil.which("python3.12", path=controlled_path) == str(fakebin / "python3.12")
    assert shutil.which("uv", path=controlled_path) == str(fakebin / "uv")
    assert shutil.which("python", path=controlled_path) is None

def test_real_posix_script_mode_and_syntax():
    path = ROOT / "run.sh"
    assert os.access(path, os.X_OK)
    subprocess.run(["sh", "-n", str(path)], check=True)
    mode = subprocess.run(["git", "ls-files", "-s", "--", "run.sh"], cwd=ROOT, text=True, capture_output=True)
    if mode.stdout.strip():
        assert "100755" in mode.stdout
    else:
        pytest.skip("Git index is read-only here; executable file mode is checked on disk")


def test_windows_batch_has_crlf_and_required_static_contracts():
    data = (ROOT / "run.bat").read_bytes()
    assert data.replace(b"\r\n", b"").find(b"\n") == -1
    content = data.decode("ascii")
    for expected in (
        "py -3", "sys.version_info < (3, 12)", ".venv\\Scripts\\streamlit.exe",
        "127.0.0.1", "8501", ".mentor-requirements.txt", "your-key-here",
        'if "%PORT:~0,1%"=="0" goto :bad_port',
        'if "%PORT:~5,1%" NEQ "" goto :bad_port',
    ):
        assert expected in content
    assert ":strip_port_zero" not in content
