"""Select current decisions before filtering, so superseded signals disappear."""

from typing import Literal

from fastapi import HTTPException, Query
from psycopg import Error
from psycopg.rows import dict_row

from ..db import connect
from .audit import publishable
from .policy import self_comparison

REPORT_VERSION = 10

# Label only the latest decision. A model call may still fail the evidence checks.
METHOD = """CASE
 WHEN l.id IS NULL THEN NULL
 WHEN jsonb_typeof(l.report->'model_calls')='number' AND l.report->'model_calls' > '0'::jsonb THEN 'model'
 WHEN l.report->>'recalled_from' IS NOT NULL OR
      (l.report->'model_calls'='0'::jsonb AND l.report->'trace' ? 'research'
       AND jsonb_typeof(l.report->'finding')='object') THEN 'memory'
 WHEN l.report->'model_calls' = '0'::jsonb THEN 'screening'
 ELSE 'unknown' END"""

LATEST = """WITH latest AS (
 SELECT DISTINCT ON (candidate_id) candidate_id,decision,report,evaluated_at,id
 FROM assessments ORDER BY candidate_id,evaluated_at DESC,id DESC
) """


def pending(db, limit, source=None, signals_only=False, fresh_only=False):
    # Interleave overdue signals with new work. Give a due signal first place.
    return db.execute(
        LATEST
        + """
    ,work AS (
      SELECT c.id,o.source,o.external_id,o.title,o.url,o.event_time,l.report,l.evaluated_at,
        CASE
          WHEN o.title ~* '(^|[^a-z])(etfs?|exchange.traded funds?|stock market|congress|veto|legislation|election)([^a-z]|$)' THEN 3
          WHEN o.source='arxiv' OR (o.source='github' AND o.external_id LIKE 'release-%%')
             OR (o.source='hn' AND o.url ~ '^https://arxiv[.]org/(abs|pdf|html)/') THEN 0
          WHEN o.source='crossref' THEN 1
          ELSE 2 END AS priority,
        coalesce(l.report->>'classification'='emerging',false) AS signal
      FROM candidates c LEFT JOIN latest l ON c.id=l.candidate_id
      JOIN LATERAL (
         SELECT * FROM observations WHERE candidate_id=c.id AND (%s::text IS NULL OR source=%s)
         AND NOT EXISTS (SELECT 1 FROM source_state st WHERE st.name=observations.source AND st.resume_at>now())
         ORDER BY CASE
                  WHEN source='arxiv' THEN 0
                  WHEN source='github' AND external_id LIKE 'release-%%' THEN 1
                  WHEN source='hn' AND url ~ '^https://arxiv[.]org/(abs|pdf|html)/' THEN 2
                  WHEN source='crossref' THEN 3 ELSE 4 END,
                  event_time DESC,external_id LIMIT 1
      ) o ON true
      WHERE l.id IS NULL OR (NOT %s AND l.decision='review' AND NOT l.report ? 'launch_checked' AND
        (((l.report->>'classification'='emerging' OR
           (o.source='crossref' AND l.report->>'reason'='metadata only'
             AND l.report->>'primary_lookup' IS NULL)) AND l.report->>'version' IS DISTINCT FROM %s)
         OR l.evaluated_at<=now()-interval '24 hours' OR EXISTS (
            SELECT 1 FROM observations obs JOIN scan_runs r ON r.id=obs.run_id
            WHERE obs.candidate_id=c.id AND r.finished>l.evaluated_at)))
    )
    , activity AS (
        SELECT obs.source, max(a.evaluated_at) AS last_assessed
        FROM assessments a JOIN observations obs ON a.candidate_id=obs.candidate_id
        GROUP BY obs.source
    ), ranked AS (
        SELECT work.*,last_assessed,
           row_number() OVER (PARTITION BY signal,source ORDER BY
             (source='crossref' AND coalesce(report->>'reason'='metadata only',false)
               AND report->>'primary_lookup' IS NULL) DESC,
             evaluated_at NULLS FIRST,priority,
             CASE WHEN external_id LIKE 'release-%%' THEN 0 ELSE 1 END,id) AS position
        FROM work LEFT JOIN activity USING (source)
    )
    SELECT id,source,external_id,title,url,event_time,report FROM ranked WHERE (NOT %s OR signal)
    ORDER BY row_number() OVER (PARTITION BY signal ORDER BY position,priority,last_assessed NULLS FIRST, evaluated_at NULLS FIRST,id),
             signal DESC LIMIT %s""",
        (source, source, fresh_only, str(REPORT_VERSION), signals_only, limit),
    ).fetchall()


def list_reports(db, kind, limit, after):
    if kind != "verified":
        return _page(db, kind, limit, after)
    # Skip invalid latest decisions without reviving earlier assessments
    # or hiding subsequent valid candidates behind an empty page.
    results = []
    while len(results) < limit:
        page = _page(db, kind, limit, after)
        for row in page:
            if publishable(row.pop("stored_report")):
                results.append(row)
                if len(results) == limit:
                    break
        if len(page) < limit:
            break
        after = page[-1]["id"]
    return results


def _page(db, kind, limit, after):
    with db.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(
            LATEST
            + """
        SELECT c.id,c.title,c.category,c.discovered,l.id AS assessment_id,l.evaluated_at,
          CASE WHEN l.decision='publish' THEN l.report END AS stored_report,
          CASE WHEN l.decision='review' THEN
            CASE WHEN l.report->>'version' IS DISTINCT FROM %s THEN l.evaluated_at
            ELSE least(l.evaluated_at+interval '24 hours', (
              SELECT min(r.finished) FROM observations obs JOIN scan_runs r ON r.id=obs.run_id
              WHERE obs.candidate_id=c.id AND r.finished>l.evaluated_at
            )) END
          END AS retry_eligible_at,
          l.report->>'classification' AS classification,l.report->>'reason' AS reason,
          l.report->'replication_search' AS replication_search,
          l.report->'research_plan' AS research_plan,
          l.report->'release_comparison' AS release_comparison,l.report->'finding' AS analysis,l.report->'evidence' AS evidence,
          CASE WHEN l.decision='publish' THEN l.report->'scores' END AS scores,
          CASE WHEN l.decision='publish' THEN l.report->'evaluation' END AS reasoning,
          CASE WHEN l.decision='publish' THEN l.report->'score_explanation' END AS score_explanation,
          (l.decision='publish') AS verified
        FROM latest l JOIN candidates c ON c.id=l.candidate_id
        WHERE c.id>%s AND l.report->>'classification'=%s AND l.decision=%s
        ORDER BY c.id LIMIT %s""",
            (
                str(REPORT_VERSION),
                after,
                kind,
                "publish" if kind == "verified" else "review",
                limit,
            ),
        ).fetchall()

    for row in rows:
        if not row["verified"]:
            row.pop("stored_report", None)
        analysis = row.get("analysis")
        if not row["verified"] and analysis and row["evidence"]:
            title = row["evidence"][0].get("title", row["title"])
            alias = (row.get("replication_search") or {}).get("introduced_name")
            issue = (row.get("research_plan") or {}).get("baseline_issue")
            if issue or self_comparison(title, analysis.get("baseline"), alias):
                row["analysis"] = {**analysis, "baseline": "unknown"}
                row["comparison_warning"] = (
                    issue or "The extracted baseline names the subject."
                )
    return rows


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
