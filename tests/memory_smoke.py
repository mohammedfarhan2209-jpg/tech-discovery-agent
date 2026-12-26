"""Phase 5 PostgreSQL checks. Roll back every fixture, including the decisions."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from psycopg.types.json import Jsonb
from test_intelligence import finding

from backend.db import connect
from backend.discovery.engine import store
from backend.discovery.model import lead
from backend.intelligence.memory import history, recall


def check():
    with connect() as db, db.transaction(force_rollback=True):
        assert db.execute("SELECT pg_try_advisory_xact_lock(8391201)").fetchone()[0]
        run = db.execute(
            "INSERT INTO scan_runs DEFAULT VALUES RETURNING id"
        ).fetchone()[0]
        db.execute(
            "INSERT INTO source_state(name) VALUES('arxiv'),('hn'),('github') ON CONFLICT DO NOTHING"
        )
        now = datetime.now(UTC)
        title = "A synthetic publication with exactly the same title every time"

        def add(source, url, added=True):
            key = uuid4().hex
            row = lead(key, title, url, now)
            assert store(db, run, source, row) is added
            assert not store(db, run, source, row)
            return db.execute(
                "SELECT candidate_id FROM observations WHERE source=%s AND external_id=%s",
                (source, key),
            ).fetchone()[0]

        origin = "https://arxiv.org/abs/9912.98765"
        one = add("arxiv", origin + "v1")
        assert one == add("hn", "https://arxiv.org/pdf/9912.98765v1.pdf", False)
        two = add("arxiv", origin + "v2")
        assert one != two
        assert history(db, one)["related"] == [
            {"label": "arXiv 9912.98765v2", "date": now}
        ]
        root = "https://github.com/demo/pkg.v2/releases/tag/"
        release = add("github", root + "v3.0")
        add("github", root + "v2.0")
        add("github", root.replace("pkg.v2", "pkgxv2") + "v1.0")
        assert history(db, release)["related"] == [
            {"label": "demo/pkg.v2 · v2.0", "date": now}
        ]

        def assess(candidate, data, when):
            return db.execute(
                """INSERT INTO assessments(candidate_id,input_hash,evaluated_at,decision,report)
                             VALUES (%s,%s,%s,'review',%s) RETURNING id""",
                (candidate, uuid4().hex, when, Jsonb(data)),
            ).fetchone()[0]

        report = {
            "primary_hash": "synthetic",
            "provider": "llama",
            "finding_version": 4,
            "finding": finding.model_dump(),
            "classification": "emerging",
            "evidence": [{"url": origin + "v1"}],
        }
        initial = assess(one, report, now - timedelta(days=1))
        assess(one, {"classification": "review"}, now)
        recent = history(db, one)
        assert recent["total"] == 2 and recent["assessments"][0]["status"] == "review"
        assert recent["assessments"][1]["stage"] == "research"
        assert not recent["assessments"][1]["current"]
        assert "finding" not in recent["assessments"][1]
        assess(one, report, now + timedelta(hours=1))
        assert recall(db, one, "synthetic", "llama", 4, now) == (
            initial,
            report["finding"],
        )
        assert recall(db, two, "synthetic", "llama", 4, now) is None
        assert recall(db, one, "different", "llama", 4, now) is None
        assert recall(db, one, "synthetic", "ollama", 4, now) is None
        assert recall(db, one, "synthetic", "llama", 5, now) is None
        for _ in range(20):
            assess(two, {}, now)
        latest = assess(two, {}, now)
        page = history(db, two)
        assert page["total"] == 21 and len(page["assessments"]) == 20
        assert page["assessments"][0]["id"] == latest
    print("Revision, release, history and bounded recall checks passed. Rolled back.")


if __name__ == "__main__":
    check()
