from psycopg import Error
from psycopg.rows import dict_row

from ..db import connect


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
            total = db.execute("SELECT count(*) AS total FROM candidates").fetchone()
            return {
                "latest": latest,
                "last_success": last["stamp"],
                "sources": sources,
                "unverified": total["total"],
                "scheduled": False,
                "next_scan": None,
            }
    except (OSError, Error):
        return {"error": "storage unavailable", "scheduled": False}
