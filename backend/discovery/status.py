from psycopg import Error
from psycopg.rows import dict_row

from ..db import connect
from ..intelligence.queue import LATEST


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
            counts = db.execute(
                LATEST
                + """
                SELECT count(*) FILTER (WHERE l.id IS NULL) AS pending,
                count(*) FILTER (WHERE l.decision='review' AND l.report->>'classification'='emerging') AS emerging,
                count(*) FILTER (WHERE l.decision='review' AND l.report->>'classification' IS DISTINCT FROM 'emerging') AS review,
                count(*) FILTER (WHERE l.decision='publish') AS verified,
                count(*) FILTER (WHERE l.decision='reject') AS rejected
                FROM candidates c LEFT JOIN latest l ON c.id=l.candidate_id"""
            ).fetchone()
            return {
                "latest": latest,
                "last_success": last["stamp"],
                "sources": sources,
                "unverified": counts["pending"] + counts["review"] + counts["emerging"],
                "counts": counts,
                "scheduled": False,
                "next_scan": None,
            }
    except (OSError, Error):
        return {"error": "storage unavailable", "scheduled": False}
