#!/bin/sh
# Manual acceptance check on an initialized, populated development database.
set -eu
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"
export PYTHONPATH="$PWD"
case "${1:-}" in
  ""|--model) ;;
  *) echo "Usage: sh scripts/check-phase3.sh [--model]" >&2; exit 2 ;;
esac
ruff check backend tests
python -m pytest -q
python tests/database_smoke.py
python tests/replay_smoke.py
python tests/signals_smoke.py
python tests/score_replay_smoke.py
python -m backend.intelligence.status
if [ "${1:-}" = "--model" ]; then
    python tests/full_trial.py
fi
