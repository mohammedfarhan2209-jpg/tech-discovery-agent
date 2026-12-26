"""Local recall. An earlier extraction is never independent evidence."""

import re
from typing import Annotated

from fastapi import HTTPException, Path
from psycopg import Error

from ..db import connect
from ..discovery.model import paper_id, project_release
from .audit import publishable


def recall(db, candidate_id, primary_hash, provider, version, cutoff):
    """Look past a metadata-only retry, but never across candidates or input changes."""
    row = db.execute(
        """SELECT id,report->'finding' FROM assessments
           WHERE candidate_id=%s AND evaluated_at<=%s
             AND report->>'primary_hash'=%s AND report->>'provider'=%s
             AND coalesce(report->>'finding_version',report->>'version')=%s
             AND jsonb_typeof(report->'finding')='object'
           ORDER BY evaluated_at DESC,id DESC LIMIT 1""",
        (candidate_id, cutoff, primary_hash, provider, str(version)),
    ).fetchone()
    return row


def family_pattern(url):
    """Build an anchored pattern only from restricted identifiers, never a title."""
    identifier = paper_id(url)
    if identifier:
        base = re.escape(identifier.partition("v")[0])
        return (
            r"^https://(arxiv\.org/((abs|html)/"
            + base
            + r"(v[1-9][0-9]*)?|pdf/"
            + base
            + r"(v[1-9][0-9]*)?(\.pdf)?)|doi\.org/10\.48550/[aA][rR][xX][iI][vV]\."
            + base
            + r"(v[1-9][0-9]*)?)$"
        )
    release = project_release(url)
    if release:
        return (
            r"^https://github\.com/"
            + re.escape(release[0])
            + r"/releases/tag/[A-Za-z0-9_.+-]+/?$"
        )
    return None


def milestone(url):
    if identifier := paper_id(url):
        return "arXiv " + identifier
    if release := project_release(url):
        return release[0] + " · " + release[1]
    return None


def decision_label(decision, report):
    if decision == "publish":
        return "verified" if publishable(report) else "audit failed"
    if decision == "reject":
        return "rejected"
    return "emerging" if report.get("classification") == "emerging" else "review"


def history(db, candidate_id):
    source = db.execute(
        """SELECT url FROM observations WHERE candidate_id=%s
           ORDER BY CASE source WHEN 'arxiv' THEN 0 WHEN 'github' THEN 1 ELSE 2 END,
                    event_time DESC,external_id LIMIT 1""",
        (candidate_id,),
    ).fetchone()
    if not source:
        raise HTTPException(404, "Unknown candidate")
    pattern = family_pattern(source[0])
    related = []
    if pattern:
        rows = db.execute(
            """SELECT url,event_time FROM (
                 SELECT DISTINCT ON (candidate_id) candidate_id,url,event_time
                 FROM observations WHERE candidate_id<>%s AND url ~ %s
                 ORDER BY candidate_id, event_time, source, external_id
               ) siblings ORDER BY event_time DESC,candidate_id DESC LIMIT 10""",
            (candidate_id, pattern),
        ).fetchall()
        related = [{"label": milestone(url), "date": date} for url, date in rows]
    rows = db.execute(
        """SELECT id,evaluated_at,decision,report,count(*) OVER ()
           FROM assessments WHERE candidate_id=%s
           ORDER BY evaluated_at DESC,id DESC LIMIT 20""",
        (candidate_id,),
    ).fetchall()
    entries = []
    for index, (key, date, decision, report, _) in enumerate(rows):
        label = decision_label(decision, report)
        evidence = report.get("evidence") or []
        first = evidence[0] if isinstance(evidence, list) and evidence else {}
        url = first.get("url") if isinstance(first, dict) else None
        finding = report.get("finding")
        stage = finding.get("stage") if isinstance(finding, dict) else None
        entries.append(
            {
                "id": key,
                "date": date,
                "status": label,
                "current": index == 0,
                "stage": stage
                if isinstance(stage, str) and label in ("verified", "emerging")
                else None,
                "version": milestone(url) if isinstance(url, str) else None,
                "recalled": bool(report.get("recalled_from")),
            }
        )
    return {
        "assessments": entries,
        "total": rows[0][-1] if rows else 0,
        "related": related,
    }


def timeline(candidate_id: Annotated[int, Path(ge=1, le=9223372036854775807)]):
    try:
        with connect() as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            return history(db, candidate_id)
    except (OSError, Error) as exc:
        raise HTTPException(503, "History unavailable") from exc
