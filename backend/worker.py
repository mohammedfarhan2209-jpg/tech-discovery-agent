"""Run a local, bounded discovery cycle. No work is scheduled on import."""

import argparse
import json
import os
import shutil
import signal
from datetime import UTC, datetime, timedelta
from threading import Event

import httpx
import psycopg

from .db import agent_ready, connect
from .discovery.engine import manual, schedule_due
from .intelligence.runner import batch
from .main import settings
from .schedule_state import STATE, exclusive, read_state, save_state, status

# Leave room for database growth and recovery.
RESERVE_MIB = 256
QUIET = timedelta(minutes=15)


def free_mib():
    return shutil.disk_usage(
        STATE.parent if STATE.parent.exists() else STATE.parent.parent
    ).free // (1024**2)


def ready():
    try:
        response = httpx.get(
            "http://127.0.0.1:18081/health", timeout=3, trust_env=False
        )
        return response.status_code == 200 and response.json().get("status") == "ok"
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def step(db, state, save, now, *, scan=manual, assess=batch, model_ready=ready):
    """One decision, using a dedicated autocommit session held until disconnect."""

    def record(phase, **changes):
        state.update(phase=phase, updated=now.isoformat(), **changes)
        save(state)
        return phase

    if not db.execute("SELECT pg_try_advisory_lock(8391201)").fetchone()[0]:
        return record("busy")
    latest = db.execute(
        "SELECT id,started,finished,status FROM scan_runs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    hours = settings.interval_hours
    if schedule_due(now, latest[1] if latest else None, hours):
        # Reserve the cycle before calling external sources, even after a crash.
        record(
            "scanning",
            next_scan=(now + timedelta(hours=hours)).isoformat(),
            assessment_due=None,
            assessed=None,
            deferred=None,
            run=None,
            result=None,
        )
        result = scan(connection=db)
        latest = db.execute(
            "SELECT id,started,finished,status FROM scan_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if (
            not latest
            or latest[0] != result["run"]
            or latest[3] not in ("complete", "partial")
        ):
            return record("scan_failed", run=result["run"], result="scan_failed")
        return record(
            "cooldown",
            run=latest[0],
            assessment_due=(latest[2] + QUIET).isoformat(),
            next_scan=(latest[1] + timedelta(hours=hours)).isoformat(),
        )

    run, started, finished, outcome = latest
    state["next_scan"] = (started + timedelta(hours=hours)).isoformat()
    if run != state.get("run"):
        # Never infer on an unrelated manual scan or an incomplete scan.
        return record(
            "interrupted" if outcome == "running" else "waiting",
            assessment_due=None,
            assessed=None,
            deferred=None,
        )
    if not state.get("assessment_due"):
        if state.get("phase") == "assessing":
            state["result"] = "interrupted"
        return record(state.get("result") or "waiting")
    if not finished or outcome not in ("complete", "partial"):
        return record("interrupted", assessment_due=None, result="interrupted")
    if now < datetime.fromisoformat(state["assessment_due"]):
        return record("cooldown")
    if not model_ready():
        return record("model_unavailable")
    # Consume the attempt before inference. A crash never replays a partial batch.
    record("assessing", assessment_due=None, result="interrupted")
    result = assess("llama", limit=5, connection=db)
    phase = "partial" if result["deferred"] else "complete"
    return record(phase, result=phase, **result)


def tick(path=STATE):
    state = read_state(path)

    def save(value):
        save_state(path, value)

    if free_mib() < RESERVE_MIB:
        state.update(
            phase="low_disk", updated=datetime.now(UTC).isoformat(), next_scan=None
        )
        save(state)
        return "low_disk"
    try:
        with connect() as db:
            db.autocommit = True
            if not agent_ready(db):
                raise RuntimeError("Database permissions are incompatible")
            now = db.execute("SELECT clock_timestamp()").fetchone()[0]
            return step(db, state, save, now)
    except (OSError, psycopg.Error, RuntimeError, httpx.HTTPError):
        state.update(phase="error", updated=datetime.now(UTC).isoformat())
        save(state)
        return "error"


def run(stop, path=STATE):
    if os.getenv("TDA_SCHEDULE_ENABLED") != "1":
        raise SystemExit("Scheduling is off. No work started.")
    with exclusive(path):
        previous = None
        while not stop.is_set():
            phase = tick(path)
            if phase != previous:
                print(json.dumps({"worker": phase}), flush=True)
                previous = phase
            stop.wait(
                300 if phase in ("error", "low_disk", "model_unavailable") else 60
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run", action="store_true", help="Explicitly start the foreground worker"
    )
    args = parser.parse_args()
    if not args.run:
        print(
            json.dumps(
                {
                    "free_mib": free_mib(),
                    "reserve_mib": RESERVE_MIB,
                    "interval_hours": settings.interval_hours,
                    **status(),
                }
            )
        )
        return
    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    try:
        run(stop)
    except BlockingIOError as exc:
        raise SystemExit("Another worker owns this checkout") from exc


if __name__ == "__main__":
    main()
