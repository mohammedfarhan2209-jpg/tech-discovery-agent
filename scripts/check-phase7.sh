#!/bin/sh
# Linux development checks with the existing local PostgreSQL database.
set -eu
cd "$(dirname "$0")/.."
case "${1:-}" in
    ""|--model) ;;
    *) echo "Usage: sh scripts/check-phase7.sh [--model]" >&2; exit 2 ;;
esac
.venv/bin/ruff check scripts/laptop.py
sh scripts/check-phase6.sh
PYTHONPATH=. .venv/bin/python tests/worker_smoke.py "$@"
PYTHONPATH=. .venv/bin/python tests/launch_smoke.py "$@"
.venv/bin/python -m backend.worker
(cd frontend && npm test && npm run build)
python3 tests/private_smoke.py
