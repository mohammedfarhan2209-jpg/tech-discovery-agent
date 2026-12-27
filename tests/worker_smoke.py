"""Exercise a complete scheduled cycle with synthetic sources and rolled-back SQL."""

import argparse
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import httpx
from full_trial import PRIMARY
from test_intelligence import finding, xml

from backend import worker
from backend.db import connect
from backend.discovery import engine
from backend.discovery.model import lead
from backend.intelligence import runner
from backend.intelligence.model import Local
from backend.schedule_state import read_state, save_state


def research_batch(*args, launches_only, **kwargs):
    # Also preserve coverage of the manual paper analysis pipeline.
    assert launches_only
    return runner.batch(*args, **kwargs)


def cycle(path, use_model):
    with connect() as db, db.transaction(force_rollback=True):
        # The adapter delegates queries and savepoints only. Worker autocommit
        # changes must not propagate to the surrounding rollback transaction.
        class Transaction:
            execute = db.execute
            transaction = db.transaction

        session = Transaction()
        if not db.execute("SELECT pg_try_advisory_xact_lock(8391201)").fetchone()[0]:
            raise RuntimeError("Scan or assessment active")
        now = db.execute("SELECT now()").fetchone()[0]
        doc = PRIMARY.model_copy(update={"date": now - timedelta(hours=1)})
        sample = lead(doc.url, doc.title, doc.url, doc.date)
        db.execute("UPDATE source_state SET resume_at=NULL WHERE name='arxiv'")
        db.execute(
            "UPDATE research_checkpoints SET available_at=now() WHERE source='arxiv'"
        )
        before = db.execute("SELECT count(*) FROM assessments").fetchone()[0]

        def scan(*, connection):
            return engine.scan(connection, None, {"arxiv": lambda *_: [sample]})

        def save(state):
            save_state(path, state)

        # Simulate a missed interval even on a freshly scanned installation.
        result = worker.step(session, {}, save, now + timedelta(days=8), scan=scan)
        assert result == "cooldown"
        state = read_state(path)
        cid = db.execute(
            "SELECT id FROM candidates WHERE first_run=%s", (state["run"],)
        ).fetchone()[0]
        db.execute("UPDATE source_state SET resume_at=NULL WHERE name='arxiv'")
        selected = [
            row
            for row in runner.pending(session, 10000, source="arxiv")
            if row[0] == cid
        ]
        assert len(selected) == 1
        requests = []

        def fixture(request):
            assert request.url.host == "export.arxiv.org"
            requests.append(request.url.path)
            return httpx.Response(
                200, content=xml(doc) if len(requests) == 1 else b"<feed/>"
            )

        # Keep the external client offline even during optional local inference.
        # Preserve the real client's loopback-only inference path.
        actual_client = httpx.Client

        def client(*args, **kwargs):
            if kwargs.get("trust_env") is False and use_model:
                return actual_client(*args, **kwargs)
            return actual_client(transport=httpx.MockTransport(fixture))

        model = (
            Local()
            if use_model
            else Mock(
                provider="llama",
                calls=1,
                return_value=finding.model_copy(
                    update={"support": doc.body.split(". ")[0] + "."}
                ),
            )
        )
        with (
            patch.object(runner, "pending", return_value=selected),
            patch.object(runner, "Local", return_value=model),
            patch.object(runner.httpx, "Client", side_effect=client),
            patch("backend.discovery.network.time.sleep"),
        ):
            result = worker.step(
                session,
                state,
                save,
                now + worker.QUIET,
                model_ready=lambda: True,
                assess=research_batch,
            )
            assert result == "complete" and read_state(path)["assessed"] == 1
            again = worker.step(
                session,
                read_state(path),
                save,
                now + worker.QUIET + timedelta(minutes=1),
            )
            assert again == "complete"
        assert len(requests) == 2 and model.calls == 1
        decision, data = db.execute(
            "SELECT decision,report FROM assessments WHERE candidate_id=%s", (cid,)
        ).fetchone()
        assert decision == "review" and data["reason"] == "no independent replication"
        assert "scores" not in data and data["evidence"][0]["url"] == doc.url
        assert (
            db.execute("SELECT count(*) FROM assessments").fetchone()[0] == before + 1
        )
    with connect() as check:
        assert not check.execute(
            "SELECT id FROM candidates WHERE id=%s", (cid,)
        ).fetchone()
        assert not check.execute(
            "SELECT id FROM scan_runs WHERE id=%s", (state["run"],)
        ).fetchone()
    print("Scan, cooldown, assessment, restart and rollback passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        cycle(Path(folder) / "worker.json", args.model)
