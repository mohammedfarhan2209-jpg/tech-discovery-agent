from psycopg import Error
from psycopg.rows import dict_row, tuple_row

from ..db import connect
from ..intelligence.status import coverage
from ..schedule_state import status as schedule_status


def report():
    try:
        with connect() as db:
            db.row_factory = dict_row
            latest = db.execute(
                "SELECT * FROM scan_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            sources = db.execute("""SELECT name,successes,failures,resume_at,added,duplicates,requests,error
              FROM source_state LEFT JOIN scan_results ON name=source AND run_id=(SELECT max(id) FROM scan_runs)
              ORDER BY name""").fetchall()
            last = db.execute(
                "SELECT max(finished) AS stamp FROM scan_runs WHERE status='complete'"
            ).fetchone()
            db.row_factory = tuple_row
            stats = coverage(db)
            counts = stats["latest"]
            counts["pending"] = counts.pop("unassessed")
            return {
                "latest": latest,
                "last_success": last["stamp"],
                "sources": sources,
                "unverified": counts["pending"] + counts["review"] + counts["emerging"],
                "counts": counts,
                "methods": stats["methods"],
                **schedule_status(),
            }
    except (OSError, Error):
        return {"error": "storage unavailable", "scheduled": False}
