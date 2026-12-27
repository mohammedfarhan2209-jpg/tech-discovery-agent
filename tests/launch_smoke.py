"""Offline launch discovery and scoring with PostgreSQL rollback and optional Qwen."""

import sys
from datetime import timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx

from backend import worker
from backend.db import connect
from backend.discovery import engine
from backend.discovery.sources import announcements
from backend.intelligence import runner
from backend.intelligence.launches import launch_feed, pending_launches
from backend.intelligence.model import LaunchAssessment, Local


def trial(real):
    with connect() as db, db.transaction(force_rollback=True):

        class Transaction:
            execute = db.execute
            transaction = db.transaction

        session = Transaction()
        assert db.execute("SELECT pg_try_advisory_xact_lock(8391201)").fetchone()[0]
        now = db.execute("SELECT now()").fetchone()[0]
        key = int(uuid4().hex[:12], 16)
        item = {
            "id": key,
            "type": "story",
            "title": "Show HN: LogFern – A local tool that finds errors in server logs",
            "text": "We launched LogFern today. Developers can now try our desktop tool. It groups duplicate errors from server logs without sending private data to a cloud service.",
            "time": int((now - timedelta(seconds=1)).timestamp()),
            "score": 17,
        }

        def fixture(request):
            assert request.url.host == "hacker-news.firebaseio.com"
            return httpx.Response(
                200,
                json={
                    "/v0/showstories.json": [key],
                    "/v0/newstories.json": [],
                    f"/v0/item/{key}.json": item,
                }[request.url.path],
            )

        db.execute("UPDATE source_state SET resume_at=NULL WHERE name='hn'")
        db.execute(
            "UPDATE research_checkpoints SET available_at=now() WHERE source='hn'"
        )
        with (
            httpx.Client(transport=httpx.MockTransport(fixture)) as client,
            patch("backend.discovery.network.time.sleep"),
        ):
            run = engine.scan(session, client, {"hn": announcements})
        assert run["sources"]["hn"]["added"] == 1, run
        db.execute("UPDATE source_state SET resume_at=NULL WHERE name='hn'")
        rows = [r for r in pending_launches(db, 500, True) if r[2] == str(key)]
        assert len(rows) == 1
        model = (
            Local()
            if real
            else Mock(
                provider="llama",
                calls=1,
                return_value=LaunchAssessment(
                    is_product=True,
                    name="LogFern",
                    explanation="Groups duplicate errors on the user's computer.",
                    opportunity={
                        "level": "moderate",
                        "reason": "Useful to developers handling local logs.",
                    },
                    impact={
                        "level": "moderate",
                        "reason": "Could reduce manual log review.",
                    },
                    future_potential={
                        "level": "unknown",
                        "reason": "No deployment data.",
                    },
                    uncertainty="Long-term adoption is unknown.",
                ),
            )
        )
        actual = httpx.Client

        def client_factory(*args, **kwargs):
            if kwargs.get("trust_env") is False and real:
                return actual(*args, **kwargs)
            return actual(transport=httpx.MockTransport(fixture))

        with (
            patch.object(runner, "pending_launches", return_value=rows),
            patch.object(runner, "Local", return_value=model),
            patch.object(runner.httpx, "Client", side_effect=client_factory),
        ):
            state = {
                "run": run["run"],
                "assessment_due": (now + worker.QUIET).isoformat(),
            }
            phase = worker.step(
                session,
                state,
                lambda _: None,
                now + worker.QUIET,
                model_ready=lambda: True,
                backlog=True,
            )
        assert phase == "complete" and state["assessed"] == 1 and model.calls == 1
        assert state["batches"] == 1 and state["backlog_due"]
        matches = [r for r in launch_feed(db)["items"] if r["id"] == rows[0][0]]
        assert len(matches) == 1 and matches[0]["name"] == "LogFern", matches
        assert not any(r[2] == str(key) for r in pending_launches(db, 500, True))
        print(matches[0]["explanation"], matches[0]["ratings"])
    print("Launch collection, local assessment, dated feed and rollback passed.")


if __name__ == "__main__":
    trial("--model" in sys.argv)
