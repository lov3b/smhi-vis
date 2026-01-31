#!/bin/sh

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
PYTHON_SCRIPT="$SCRIPT_DIR/main.py"

if ! command -v uv >/dev/null 2>&1; then
    echo "Error: 'uv' is not installed."
    echo " Please install it: curl -LsSf https://astral.sh/uv/install.sh | sh"
    exit 1
fi

uv run "$PYTHON_SCRIPT" "$@"
