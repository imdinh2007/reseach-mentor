#!/bin/sh
set -eu

cd "$(dirname "$0")"

is_supported_python() {
    "$1" -c 'import sys; sys.exit(sys.version_info < (3, 12))' >/dev/null 2>&1
}

# Pick an interpreter, checking an explicit choice just like PATH choices.
if [ "${PYTHON+x}" = x ]; then
    PY=$PYTHON
    if ! is_supported_python "$PY"; then
        echo "PYTHON must point to Python 3.12 or newer." >&2
        exit 1
    fi
else
    PY=
    for candidate in python3.14 python3.13 python3.12 python3; do
        if command -v "$candidate" >/dev/null 2>&1 && is_supported_python "$candidate"; then
            PY=$(command -v "$candidate")
            break
        fi
    done
    if [ -z "$PY" ]; then
        echo "Research Paper Mentor needs Python 3.12 or newer. Install it from python.org or your package manager, or set PYTHON=/path/to/python3.12" >&2
        exit 1
    fi
fi
PY_VERSION=$("$PY" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')
echo "Using $PY (Python $PY_VERSION)."

venv_existed=0
if [ -e .venv ]; then
    venv_existed=1
fi
if [ "$venv_existed" -eq 1 ]; then
    if [ ! -x .venv/bin/python ]; then
        echo "The existing .venv has no executable .venv/bin/python. Delete .venv and run again." >&2
        exit 1
    fi
else
    if ! "$PY" -m venv .venv; then
        # Only clean up the incomplete environment this run just created.
        if [ -e .venv ]; then rm -rf .venv; fi
        if command -v uv >/dev/null 2>&1; then
            uv venv --python "$PY" .venv || {
                echo "Could not create .venv with Python or uv." >&2
                exit 1
            }
        else
            echo "Could not create .venv. On Debian/Ubuntu run: sudo apt install python3-venv (or install uv)" >&2
            exit 1
        fi
    fi
    if [ ! -x .venv/bin/python ]; then
        echo "Could not create .venv with an executable .venv/bin/python." >&2
        exit 1
    fi
fi

if ! .venv/bin/python -c 'import sys; sys.exit(sys.version_info < (3, 12))' >/dev/null 2>&1; then
    echo "The Python in .venv is older than 3.12. Delete .venv and run this script again." >&2
    exit 1
fi

if [ ! -f .venv/.mentor-requirements.txt ] || ! cmp -s requirements.txt .venv/.mentor-requirements.txt; then
    if .venv/bin/python -m pip --version >/dev/null 2>&1; then
        .venv/bin/python -m pip install -r requirements.txt || exit $?
    elif command -v uv >/dev/null 2>&1; then
        uv pip install --python .venv/bin/python -r requirements.txt || exit $?
    else
        echo "Cannot install dependencies: pip is unavailable in .venv and uv is not installed." >&2
        exit 1
    fi
    cp requirements.txt .venv/.mentor-requirements.txt
else
    echo "Dependencies up to date."
fi

# Ask python-dotenv whether the app can see a key. Print only an exit status.
if ! .venv/bin/python -c 'import os, sys
try:
    from dotenv import load_dotenv
    load_dotenv(".env", override=False)
    names = ("DEEPSEEK_API_KEY", "ANTHROPIC_API_KEY")
    usable = any(os.environ.get(name, "").strip() not in ("", "your-key-here") for name in names)
except Exception:
    usable = False
sys.exit(0 if usable else 1)' >/dev/null 2>&1; then
    echo "No AI key found. The app still opens; you can paste a key in the sidebar. See .env.example."
fi

HOST=${HOST:-127.0.0.1}
PORT=${PORT:-8501}
case "$PORT" in
    ''|*[!0-9]*) echo "PORT must be a number from 1 to 65535." >&2; exit 1 ;;
esac
port_length=${#PORT}
if [ "$port_length" -gt 5 ] || [ "${PORT#0}" != "$PORT" ]; then
    echo "PORT must be a number from 1 to 65535 with no leading zeros." >&2
    exit 1
fi
if [ "$PORT" -lt 1 ] || [ "$PORT" -gt 65535 ]; then
    echo "PORT must be a number from 1 to 65535 with no leading zeros." >&2
    exit 1
fi
case "$HOST" in
    127.0.0.1|localhost|::1) ;;
    *) echo "Warning: other devices on the network can use the app and spend your API key." >&2 ;;
esac
echo "Open http://$HOST:$PORT in your browser."
exec .venv/bin/streamlit run app.py --server.address "$HOST" --server.port "$PORT" "$@"
