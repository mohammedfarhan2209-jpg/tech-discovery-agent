"""Read-only candidate summaries. Never return full assessment records."""

from typing import Annotated

from fastapi import HTTPException, Query
from psycopg import Error
from psycopg.rows import dict_row

from ..db import connect
from .audit import publishable
from .queue import METHOD


def summarize(row):
    decision = row.pop("decision")
    report = row.pop("publication")
    if decision is None:
        status = "pending"
    elif decision == "publish":
        if publishable(report):
            status = "verified"
        else:
            status = "review"
            row["reason"] = "score audit failed"
    elif decision == "reject":
        status = "rejected"
    elif row["classification"] == "emerging":
        status = "emerging"
    else:
        status = "review"
    row.pop("classification")
    return {**row, "status": status}


def page(db, after=0, limit=100, ids=None):
    with db.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            f"""
          SELECT c.id, c.title, c.category, c.discovered, l.id AS assessment_id,
                 l.evaluated_at, l.decision, l.report->>'classification' AS classification,
                 l.report->>'reason' AS reason, l.report->'model_calls' AS model_calls,
                 {METHOD} AS method, l.report->>'primary_lookup' AS primary_lookup,
                 CASE WHEN l.decision='review' AND l.report->>'classification'='review'
                         AND l.report->>'reason'='no independent replication'
                      THEN l.report->'preliminary' END AS preliminary,
                 CASE WHEN l.decision='publish' THEN l.report END AS publication,
                 coalesce(s.sources, '[]') AS sources
          FROM candidates c
          LEFT JOIN LATERAL (
            SELECT id, evaluated_at, decision, report FROM assessments
            WHERE candidate_id=c.id ORDER BY evaluated_at DESC, id DESC LIMIT 1
          ) l ON true
          LEFT JOIN LATERAL (
            SELECT jsonb_agg(jsonb_build_object('name',source,'date',event_time,'url',
              CASE WHEN source='hn' THEN CASE WHEN external_id ~ '^[0-9]+$'
                  THEN 'https://news.ycombinator.com/item?id=' || external_id END
                   ELSE url END) ORDER BY source) AS sources
            FROM (SELECT DISTINCT ON (source) source,event_time,external_id,url
                  FROM observations WHERE candidate_id=c.id
                  ORDER BY source,event_time DESC,external_id) observations_by_source
          ) s ON true
          WHERE c.id > %s AND (%s::bigint[] IS NULL OR c.id=ANY(%s::bigint[]))
          ORDER BY c.id LIMIT %s
        """,
            (after, ids, ids, limit),
        ).fetchall()
    return [summarize(row) for row in rows]


def candidates(
    after: Annotated[int, Query(ge=0, le=9223372036854775807)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
):
    try:
        with connect() as db:
            db.execute("SET TRANSACTION READ ONLY")
            return page(db, after, limit)
    except (Error, OSError) as exc:
        raise HTTPException(503, "Candidate storage unavailable") from exc
