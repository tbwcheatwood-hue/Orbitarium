#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"

if [ "${1:-}" = "--setup" ]; then
    python3 -m venv .venv
    ./.venv/bin/python -m pip install --upgrade pip
    ./.venv/bin/python -m pip install -r requirements.txt
    echo "Orbitarium setup complete. Run ./Launch-Orbitarium.sh"
    exit 0
fi

if [ -x .venv/bin/python ]; then
    exec .venv/bin/python app.py "$@"
fi
exec python3 app.py "$@"
