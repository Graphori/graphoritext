#!/usr/bin/env sh
# GraphoriText from source on Linux/macOS. First run creates .venv and installs the dependencies.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt || exit 1
fi
exec .venv/bin/python app.py "$@"
