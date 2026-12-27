import json
from contextlib import nullcontext
from datetime import timedelta
from xml.etree.ElementTree import ParseError

import httpx
from psycopg.types.json import Jsonb

from ..db import connect
from .network import Deferred, Fetch
from .sources import COLLECTORS, LAUNCH_COLLECTORS


def store(db, run, source, row):
    if db.execute(
        "SELECT 1 FROM observations WHERE source=%s AND external_id=%s",
        (source, row.key),
    ).fetchone():
        return False
    keys = row.fingerprints()
    match = db.execute(
        "SELECT candidate_id FROM candidate_keys WHERE fingerprint=ANY(%s) ORDER BY candidate_id LIMIT 1",
        (keys,),
    ).fetchone()
    if match:
        cid = match[0]
    else:
        cid = db.execute(
            "INSERT INTO candidates(title,category,first_run) VALUES(%s,%s,%s) RETURNING id",
            (row.title, row.domain, run),
        ).fetchone()[0]
    for key in keys:
        db.execute(
            "INSERT INTO candidate_keys VALUES(%s,%s) ON CONFLICT DO NOTHING",
            (key, cid),
        )
    db.execute(
        "INSERT INTO observations(source,external_id,candidate_id,title,url,event_time,run_id) VALUES(%s,%s,%s,%s,%s,%s,%s)",
        (source, row.key, cid, row.title, row.url, row.when, run),
    )
    return match is None


def collect(db, run, name, collector, client):
    db.execute(
        "INSERT INTO source_state(name) VALUES(%s) ON CONFLICT DO NOTHING", (name,)
    )
    state, paused = db.execute(
        "SELECT checkpoint,resume_at>now() FROM source_state WHERE name=%s", (name,)
    ).fetchone()

    def pause(seconds):
        db.execute(
            "UPDATE source_state SET resume_at=greatest(resume_at,now()+%s) WHERE name=%s",
            (timedelta(seconds=min(seconds, 31536000)), name),
        )

    fetch = Fetch(name, state, client, pause)
    error = None
    added = duplicates = 0
    if paused:
        error = "cooldown"
    else:
        # Reserve a full request budget before sending any request, even on crash.
        pause({"github": 900, "hn": 300, "crossref": 60, "arxiv": 60}[name])
        try:
            rows = list(collector(fetch, state))
        except (
            Deferred,
            httpx.HTTPError,
            ParseError,
            ValueError,
            TypeError,
            LookupError,
            AttributeError,
            OverflowError,
            OSError,
        ) as exc:
            error = type(exc).__name__
            pause(900)
    with db.transaction():
        if not error:
            for row in rows:
                if store(db, run, name, row):
                    added += 1
                else:
                    duplicates += 1
            db.execute(
                "UPDATE source_state SET checkpoint=%s,successes=successes+1 WHERE name=%s",
                (Jsonb(state), name),
            )
        elif not paused:
            db.execute(
                "UPDATE source_state SET failures=failures+1 WHERE name=%s", (name,)
            )
        db.execute(
            "INSERT INTO scan_results VALUES(%s,%s,%s,%s,%s,%s)",
            (run, name, added, duplicates, fetch.count, error),
        )
    return {
        "added": added,
        "duplicates": duplicates,
        "requests": fetch.count,
        "error": error,
    }


def scan(db, client, collectors=COLLECTORS):
    # The dedicated session owns the advisory lock until disconnect.
    db.autocommit = True
    if not db.execute("SELECT pg_try_advisory_lock(8391201)").fetchone()[0]:
        raise RuntimeError("scan already running")
    try:
        db.execute(
            "UPDATE scan_runs SET status='interrupted',finished=now() WHERE status='running'"
        )
        run = db.execute(
            "INSERT INTO scan_runs DEFAULT VALUES RETURNING id"
        ).fetchone()[0]
        results = {
            name: collect(db, run, name, collector, client)
            for name, collector in collectors.items()
        }
        successes = sum(not r["error"] for r in results.values())
        status = (
            "complete"
            if successes == len(results)
            else "partial"
            if successes
            else "failed"
        )
        db.execute(
            "UPDATE scan_runs SET status=%s,finished=now() WHERE id=%s", (status, run)
        )
        return {"run": run, "status": status, "sources": results}
    finally:
        db.execute("SELECT pg_advisory_unlock(8391201)")


def launch_scan(*, connection):
    return manual(connection=connection, collectors=LAUNCH_COLLECTORS)


def manual(*, connection=None, collectors=COLLECTORS):
    with (
        connect() if connection is None else nullcontext(connection) as db,
        httpx.Client(
            timeout=15,
            headers={
                "User-Agent": "TechDiscoveryAgent/0.2",
                "Accept-Encoding": "identity",
            },
        ) as client,
    ):
        return scan(db, client, collectors)


def schedule_due(now, last_started, hours):
    """Pure scheduling policy for a future worker. Never starts a timer."""
    if not 1 <= hours <= 168:
        raise ValueError
    return last_started is None or now >= last_started + timedelta(hours=hours)


if __name__ == "__main__":
    print(json.dumps(manual()))


def worker_tick(*, enabled=False, hours=6, execute=manual):
    """Single tick for an external timer. No timer is registered by this module."""
    from datetime import UTC, datetime

    if not enabled:
        return None
    with connect() as db:
        last = db.execute("SELECT max(started) FROM scan_runs").fetchone()[0]
    if schedule_due(datetime.now(UTC), last, hours):
        return execute()
    return None
