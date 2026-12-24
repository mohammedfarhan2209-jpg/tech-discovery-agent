"""Explicit integration check. All test records roll back."""

from backend.db import connect
from backend.discovery.engine import collect, store
from backend.discovery.model import Lead
from backend.discovery.status import report


def check():
    with connect() as db:
        run = db.execute(
            "INSERT INTO scan_runs DEFAULT VALUES RETURNING id"
        ).fetchone()[0]
        rows = db.execute(
            "SELECT source,external_id,title,url,event_time FROM observations"
        ).fetchall()
        assert rows
        for name, *fields in rows:
            assert not store(db, run, name, Lead(*fields, "Other"))
        print("Replayed", len(rows), "observations without adding candidates")
        assert not store(
            db,
            run,
            "hn",
            Lead("fixture-ref", "Independent report", rows[0][3], rows[0][4], "Other"),
        )
        db.execute("UPDATE source_state SET resume_at=NULL WHERE name='hn'")

        # A different headline and PDF path still describe the same paper.
        original = Lead(
            "fixture-abs",
            "Article",
            "https://arxiv.org/abs/2501.10001v1",
            rows[0][4],
            "Other",
        )
        store(db, run, "arxiv", original)
        pdf = original.url.replace("/abs/", "/pdf/") + ".pdf"
        assert not store(
            db,
            run,
            "hn",
            Lead("fixture-pdf", "Paper link", pdf, original.when, "Other"),
        )
        assert (
            db.execute(
                """SELECT candidate_id FROM observations WHERE source='hn' AND external_id='fixture-pdf'"""
            ).fetchone()
            == db.execute(
                "SELECT candidate_id FROM observations WHERE source='arxiv' AND external_id=%s",
                (original.key,),
            ).fetchone()
        )

        def fail(get, state):
            state["seen"] = [-1]
            raise ValueError("fixture failure")

        before = db.execute(
            "SELECT checkpoint FROM source_state WHERE name='hn'"
        ).fetchone()
        assert collect(db, run, "hn", fail, None)["error"] == "ValueError"
        assert (
            db.execute("SELECT checkpoint FROM source_state WHERE name='hn'").fetchone()
            == before
        )
        assert collect(db, run, "arxiv", lambda *_: [], None)["error"] in (
            None,
            "cooldown",
        )
        db.rollback()
    print("Checkpoint preserved on failure", report()["unverified"])


if __name__ == "__main__":
    check()
