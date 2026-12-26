"""Run after ingestion. Exercise lifecycle transitions in a rolled-back transaction."""

from uuid import uuid4

from psycopg.types.json import Jsonb
from test_intelligence import now, run

from backend.db import connect
from backend.intelligence.catalog import page
from backend.intelligence.queue import REPORT_VERSION, list_reports, pending
from backend.intelligence.runner import checked_report
from backend.intelligence.status import coverage


def check():
    with connect() as db, db.transaction(force_rollback=True):
        plan = {
            "baseline_issue": "baseline unspecified",
            "needed": [
                "independent replication",
                "distinct baseline in primary",
                "quantified gain over baseline",
            ],
            "missing_primary_topics": [],
        }

        def add(kind, decision, age, version=REPORT_VERSION, report=None):
            db.execute(
                """INSERT INTO assessments(candidate_id,input_hash,decision,report,evaluated_at)
            VALUES(%s,%s,%s,%s,now() - %s * interval '1 hour')""",
                (
                    cid,
                    uuid4().hex,
                    decision,
                    Jsonb(
                        report
                        or {
                            "classification": kind,
                            "scores": {"overall": 95},
                            "version": version,
                            "finding": {"baseline": "no baseline"},
                            "evidence": [{"title": "Demo"}],
                            "research_plan": plan
                            if kind == "emerging" and version == REPORT_VERSION
                            else None,
                        }
                    ),
                    age,
                ),
            )

        def current(kind):
            return [r for r in list_reports(db, kind, 5, cid - 1) if r["id"] == cid]

        assert db.execute("SELECT pg_try_advisory_xact_lock(8391201)").fetchone()[0]
        # Fixture-only cooldowns inside this rollback transaction. No network calls.
        db.execute("UPDATE source_state SET resume_at=NULL")
        rows = pending(db, 500)
        batch = rows[:5]
        regular = [
            row for row in rows if (row[-1] or {}).get("classification") != "emerging"
        ]
        if len({row[1] for row in regular}) >= 4:
            assert len({row[1] for row in regular[:4]}) == 4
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
        before = coverage(db)
        assert sum(before["methods"].values()) == before["assessed"]
        for method, fields in (
            ("screening", {"model_calls": 0}),
            ("memory", {"model_calls": 0, "recalled_from": 10}),
            ("memory", {"model_calls": 0, "trace": ["research"], "finding": {}}),
            ("model", {"model_calls": 1}),
        ):
            add("review", "review", 26, report=fields)
            assert page(db, ids=[cid])[0]["method"] == method
            assert coverage(db)["methods"][method] == before["methods"][method] + 1
        add("emerging", "review", 25)
        # Existing signals can be older than this 25-hour fixture. Check the
        # actual priority and alternation contract without assuming a fresh DB.
        due_ids = [r[0] for r in pending(db, before["candidates"], signals_only=True)]
        assert cid in due_ids
        assert all(
            r[-1] is None for r in pending(db, before["candidates"], fresh_only=True)
        )
        first, second = pending(db, 2)
        assert first[0] == due_ids[0] and first[-1]["classification"] == "emerging"
        assert (second[-1] or {}).get("classification") != "emerging"
        add("emerging", "review", 0, REPORT_VERSION - 1)
        stale = current("emerging")[0]
        assert stale["research_plan"] is None
        assert stale["retry_eligible_at"] == stale["evaluated_at"]
        due = pending(db, 500, signals_only=True)
        assert cid in [r[0] for r in due]
        assert all(r[-1]["classification"] == "emerging" for r in due)
        assert cid in [r[0] for r in pending(db, 500)]
        add("emerging", "review", 0)
        assert cid not in [r[0] for r in pending(db, 500)]
        fresh = current("emerging")[0]
        assert fresh["research_plan"] == plan
        assert fresh["analysis"]["baseline"] == "unknown"
        assert fresh["comparison_warning"] == plan["baseline_issue"]
        assert fresh["retry_eligible_at"] > fresh["evaluated_at"]
        assert coverage(db)["assessed"] == before["assessed"] + 1
        assert coverage(db)["latest"]["emerging"] == before["latest"]["emerging"] + 1

        assert current("emerging")[0]["scores"] is None and not current("verified")
        add("emerging", "review", 0)
        assert cid not in [r[0] for r in pending(db, 500)]
        add("verified", "publish", 0)
        assert not current("verified") and not current("emerging")
        assert coverage(db)["latest"]["verified"] == before["latest"]["verified"]
        valid = checked_report(run(), 75, now)
        add("verified", "publish", 0, report=valid)
        verified = current("verified")[0]
        assert (
            verified["verified"]
            and verified["assessment_id"]
            and "stored_report" not in verified
        )
        assert coverage(db)["latest"]["verified"] == before["latest"]["verified"] + 1
        valid["scores"]["overall"] = 99
        add("verified", "publish", 0, report=valid)
        assert not current("verified") and not current("emerging")
        assert coverage(db)["latest"]["verified"] == before["latest"]["verified"]
        add("review", "review", 0)
        assert not current("verified") and not current("emerging")
        after = coverage(db)
        assert after["latest"]["emerging"] == before["latest"]["emerging"]
        assert after["latest"]["review"] == before["latest"]["review"] + 1
        assert sum(after["latest"].values()) == after["candidates"]
        rows = pending(db, 1, source="crossref", fresh_only=True)
        if rows:
            cid = rows[0][0]
            old = {"reason": "metadata only", "version": REPORT_VERSION - 1}
            add("review", "review", 0, report=old)
            assert cid in [r[0] for r in pending(db, 500, source="crossref")]
            add(
                "review",
                "review",
                0,
                report={
                    **old,
                    "version": REPORT_VERSION,
                    "primary_lookup": "crossref_metadata",
                },
            )
            assert cid not in [r[0] for r in pending(db, 500, source="crossref")]
    print("Queue, cooldown, promotion and withdrawal passed. Rolled back.")


if __name__ == "__main__":
    check()
