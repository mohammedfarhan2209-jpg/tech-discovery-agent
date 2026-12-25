"""Check synthetic assessment replay after a PostgreSQL JSONB round trip."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from psycopg.types.json import Jsonb
from test_intelligence import a, b, now, run

from backend.db import connect
from backend.intelligence.replay import replay_assessment
from backend.intelligence.runner import checked_report


def check():
    with (
        TemporaryDirectory() as directory,
        connect() as db,
        db.transaction(force_rollback=True),
    ):
        assert db.execute("SELECT pg_try_advisory_xact_lock(8391201)").fetchone()[0]
        cid = db.execute("SELECT min(id) FROM candidates").fetchone()[0]
        assert cid is not None, "Run after ingestion"
        files = [Path(directory) / name for name in ("primary.json", "study.json")]
        for path, doc in zip(files, (a, b), strict=True):
            path.write_text(doc.model_dump_json())
        for threshold, expected in [(75, "publish"), (76, "reject")]:
            data = checked_report(run(threshold=threshold), threshold, now)
            aid = db.execute(
                """INSERT INTO assessments(candidate_id,input_hash,decision,report)
                VALUES(%s,%s,%s,%s) RETURNING id""",
                (cid, uuid4().hex, data["decision"], Jsonb(data)),
            ).fetchone()[0]
            saved = replay_assessment(db, aid)
            assert (
                saved["check"] == "stored citations" and saved["decision"] == expected
            )
            assert saved["scores"] == data["scores"]
            replayed = replay_assessment(db, aid, *files)
            assert replayed["decision"] == expected
            assert replayed["scores"] == data["scores"]
    print("Both synthetic scores reproduced from PostgreSQL. Rolled back.")


if __name__ == "__main__":
    check()
