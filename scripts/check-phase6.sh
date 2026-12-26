#!/bin/sh
# Run from this repository with the local development database initialized.
set -eu
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"
export PYTHONPATH="$PWD"
if [ "$#" -gt 1 ]; then
    echo "Usage: sh scripts/check-phase6.sh [absolute-path-to-private-records]" >&2
    exit 2
fi
sh scripts/check-phase3.sh
python tests/memory_smoke.py
python tests/evaluation.py --database
if [ "$#" -eq 1 ]; then
    python tests/replication_trial.py --folder "$1"
    python tests/replication_trial.py --folder "$1" --additional
    python tests/model_evaluation.py "$1"
fi
