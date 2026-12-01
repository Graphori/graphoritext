#!/usr/bin/env sh
# Runs the whole test suite without a screen (works on a cloud machine / CI).
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt || exit 1
fi
QT_QPA_PLATFORM=offscreen exec .venv/bin/python -m unittest discover -s tests "$@"
