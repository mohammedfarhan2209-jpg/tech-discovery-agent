"""Run after ingestion. Exercise lifecycle transitions in a rolled-back transaction."""

from uuid import uuid4

from psycopg.types.json import Jsonb

from backend.db import connect
from backend.intelligence.queue import list_reports, pending


def check():
    with connect() as db, db.transaction(force_rollback=True):

        def add(kind, decision, age):
            db.execute(
                """INSERT INTO assessments(candidate_id,input_hash,decision,report,evaluated_at)
            VALUES(%s,%s,%s,%s,now() - %s * interval '1 hour')""",
                (
                    cid,
                    uuid4().hex,
                    decision,
                    Jsonb({"classification": kind, "scores": {"overall": 95}}),
                    age,
                ),
            )

        def current(kind):
            return [r for r in list_reports(db, kind, 5, cid - 1) if r["id"] == cid]

        assert db.execute("SELECT pg_try_advisory_xact_lock(8391201)").fetchone()[0]
        # Fixture-only cooldowns inside this rollback transaction. No network calls.
        db.execute("UPDATE source_state SET resume_at=NULL")
        batch = pending(db, 5)
        if len({row[1] for row in pending(db, 500)}) >= 4:
            assert len({row[1] for row in batch[:4]}) == 4
        for source in {row[1] for row in batch}:
            assert all(row[1] == source for row in pending(db, 5, source))
        db.execute(
            "UPDATE source_state SET resume_at=now()+interval '1 hour' WHERE name='github'"
        )
        assert not pending(db, 5, "github")
        db.execute("UPDATE source_state SET resume_at=NULL WHERE name='github'")
        cid = db.execute("""SELECT min(candidate_id) FROM observations
        WHERE candidate_id NOT IN (SELECT candidate_id FROM assessments)""").fetchone()[
            0
        ]
        assert cid
        add("emerging", "review", 25)
        assert pending(db, 2)[0][0] == cid
        assert current("emerging")[0]["scores"] is None and not current("verified")
        add("emerging", "review", 0)
        assert cid not in [r[0] for r in pending(db, 500)]
        add("verified", "publish", 0)
        assert current("verified")[0]["verified"] and not current("emerging")
        add("review", "review", 0)
        assert not current("verified") and not current("emerging")
    print("Queue, cooldown, promotion and withdrawal passed. Rolled back.")


if __name__ == "__main__":
    check()
