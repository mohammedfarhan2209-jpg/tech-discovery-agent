"""Select current decisions before filtering, so superseded signals disappear."""

from typing import Literal

from fastapi import HTTPException, Query
from psycopg import Error
from psycopg.rows import dict_row

from ..db import connect

LATEST = """WITH latest AS (
 SELECT DISTINCT ON (candidate_id) candidate_id,decision,report,evaluated_at,id
 FROM assessments ORDER BY candidate_id,evaluated_at DESC,id DESC
) """


def pending(db, limit, source=None):
    # Interleave overdue signals with new work. Give a due signal first place.
    return db.execute(
        LATEST
        + """
    ,work AS (
      SELECT c.id,o.source,o.external_id,o.title,o.url,o.event_time,l.report,l.evaluated_at,
        coalesce(l.report->>'classification'='emerging',false) AS signal
      FROM candidates c LEFT JOIN latest l ON c.id=l.candidate_id
      JOIN LATERAL (
         SELECT * FROM observations WHERE candidate_id=c.id AND (%s::text IS NULL OR source=%s)
         AND NOT EXISTS (SELECT 1 FROM source_state st WHERE st.name=observations.source AND st.resume_at>now())
         ORDER BY CASE source WHEN 'arxiv' THEN 0 WHEN 'github' THEN 1 ELSE 2 END,
                  event_time DESC,external_id LIMIT 1
      ) o ON true
      WHERE l.id IS NULL OR (l.decision='review' AND
        (l.evaluated_at<=now()-interval '24 hours' OR EXISTS (
            SELECT 1 FROM observations obs JOIN scan_runs r ON r.id=obs.run_id
            WHERE obs.candidate_id=c.id AND r.finished>l.evaluated_at)))
    )
    , activity AS (
        SELECT obs.source, max(a.evaluated_at) AS last_assessed
        FROM assessments a JOIN observations obs ON a.candidate_id=obs.candidate_id
        GROUP BY obs.source
    ), ranked AS (
        SELECT work.*,last_assessed,
           row_number() OVER (PARTITION BY signal,source ORDER BY evaluated_at NULLS FIRST,
             CASE WHEN external_id LIKE 'release-%%' THEN 0 ELSE 1 END,id) AS position
        FROM work LEFT JOIN activity USING (source)
    )
    SELECT id,source,external_id,title,url,event_time,report FROM ranked
    ORDER BY row_number() OVER (PARTITION BY signal ORDER BY position,last_assessed NULLS FIRST, evaluated_at NULLS FIRST,id),
             signal DESC LIMIT %s""",
        (source, source, limit),
    ).fetchall()


def list_reports(db, kind, limit, after):
    with db.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            LATEST
            + """
        SELECT c.id,c.title,c.category,l.evaluated_at,
          CASE WHEN l.decision='review' THEN l.evaluated_at+interval '24 hours' END AS retry_eligible_at,
          l.report->>'classification' AS classification,l.report->>'reason' AS reason,
          l.report->'release_comparison' AS release_comparison,l.report->'finding' AS analysis,l.report->'evidence' AS evidence,
          CASE WHEN l.decision='publish' THEN l.report->'scores' END AS scores,
          CASE WHEN l.decision='publish' THEN l.report->'evaluation' END AS reasoning,
          CASE WHEN l.decision='publish' THEN l.report->'score_explanation' END AS score_explanation,
          (l.decision='publish') AS verified
        FROM latest l JOIN candidates c ON c.id=l.candidate_id
        WHERE c.id>%s AND l.report->>'classification'=%s AND l.decision=%s
        ORDER BY c.id LIMIT %s""",
            (after, kind, "publish" if kind == "verified" else "review", limit),
        ).fetchall()


def reports(
    kind: Literal["emerging", "verified"],
    limit: int = Query(20, ge=1, le=100),
    after: int = Query(0, ge=0, le=9223372036854775807),
):
    try:
        with connect() as db:
            return list_reports(db, kind, limit, after)
    except (OSError, Error) as exc:
        raise HTTPException(503, "Assessment storage unavailable") from exc
