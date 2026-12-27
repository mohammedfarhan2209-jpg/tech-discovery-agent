"""Run a local, bounded discovery cycle. No work is scheduled on import."""

import argparse
import json
import os
import shutil
import signal
from datetime import UTC, datetime, timedelta
from threading import Event
from time import monotonic

import httpx
import psycopg

from .db import agent_ready, connect
from .discovery.engine import launch_scan, schedule_due
from .intelligence.launches import RECENT
from .intelligence.runner import batch
from .main import settings
from .schedule_state import STATE, exclusive, read_state, save_state, status

# Leave room for database growth and recovery.
RESERVE_MIB = 256
QUIET = timedelta(minutes=15)
BACKLOG_GAP = timedelta(minutes=20)
MAX_BATCHES = 16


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


def step(
    db,
    state,
    save,
    now,
    *,
    scan=launch_scan,
    assess=batch,
    model_ready=ready,
    backlog=False,
):
    """One decision, using a dedicated autocommit session held until disconnect."""

    def record(phase, **changes):
        state.update(phase=phase, updated=now.isoformat(), **changes)
        save(state)
        return phase

    state.update(backlog=backlog, backlog_due=None)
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
            batches=0,
            batch_finished=None,
            drained=False,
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
            batches=0,
        )
    extra = not state.get("assessment_due")
    count = state.get("batches", 1 if extra else 0)
    if extra:
        if state.get("phase") == "assessing":
            state["result"] = "interrupted"
        previous = state.get("result") or "waiting"
        if (
            not backlog
            or previous not in ("complete", "partial")
            or count >= MAX_BATCHES
            or state.get("drained")
            or not finished
            or outcome not in ("complete", "partial")
        ):
            return record(previous)
        # Older checkpoints recorded the run and its result but no batch time.
        last = state.get("batch_finished")
        if not last:
            # Conservatively use the previous worker's last heartbeat once.
            last = state.get("updated") or (finished + QUIET).isoformat()
            state.update(batch_finished=last, batches=count)
        due = max(datetime.fromisoformat(last), finished + QUIET) + BACKLOG_GAP
        if max(now, due) + QUIET >= started + timedelta(hours=hours):
            return record(previous)
        state["backlog_due"] = due.isoformat()
        if now < due:
            return record("backlog_wait")
        if not db.execute(
            RECENT + "SELECT EXISTS (SELECT 1 FROM recent WHERE NOT checked)"
        ).fetchone()[0]:
            return record(previous, drained=True, backlog_due=None)
    if not finished or outcome not in ("complete", "partial"):
        return record("interrupted", assessment_due=None, result="interrupted")
    if not extra and now < datetime.fromisoformat(state["assessment_due"]):
        return record("cooldown")
    if not model_ready():
        return record("model_unavailable")
    # Consume the attempt before inference. A crash never replays a partial batch.
    record(
        "assessing",
        assessment_due=None,
        backlog_due=None,
        result="interrupted",
        batches=count + 1,
    )
    start_time = monotonic()
    result = assess(
        "llama", limit=5, connection=db, fresh_only=extra, launches_only=True
    )
    done = now + timedelta(seconds=monotonic() - start_time)
    phase = "partial" if result["deferred"] else "complete"
    due = done + BACKLOG_GAP
    more = (
        backlog
        and count + 1 < MAX_BATCHES
        and due + QUIET < started + timedelta(hours=hours)
    )
    return record(
        phase,
        result=phase,
        batch_finished=done.isoformat(),
        backlog_due=due.isoformat() if more else None,
        **result,
    )


def tick(path=STATE, *, backlog=False):
    state = read_state(path)
    state.update(backlog=backlog, backlog_due=None)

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
            return step(db, state, save, now, backlog=backlog)
    except (OSError, psycopg.Error, RuntimeError, httpx.HTTPError):
        state.update(phase="error", updated=datetime.now(UTC).isoformat())
        save(state)
        return "error"


def run(stop, path=STATE, *, backlog=False):
    if os.getenv("TDA_SCHEDULE_ENABLED") != "1":
        raise SystemExit("Scheduling is off. No work started.")
    with exclusive(path):
        previous = None
        while not stop.is_set():
            phase = tick(path, backlog=backlog)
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
    parser.add_argument(
        "--backlog", action="store_true", help="Process fresh candidates between scans"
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
        run(stop, backlog=args.backlog)
    except BlockingIOError as exc:
        raise SystemExit("Another worker owns this checkout") from exc


if __name__ == "__main__":
    main()
