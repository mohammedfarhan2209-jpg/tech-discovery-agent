"""Read-only coverage report for local assessments, without model or network calls."""

import json

from ..db import connect
from .audit import publishable
from .queue import LATEST, METHOD


def coverage(db):
    # One snapshot, including candidates with no assessment and legacy reviews.
    rows = db.execute(
        LATEST
        + f"""
        SELECT CASE
            WHEN l.id IS NULL THEN 'unassessed'
            WHEN l.decision='publish' AND l.report->>'classification'='verified' THEN 'verified'
            WHEN l.decision='reject' THEN 'rejected'
            WHEN l.decision='review' AND l.report->>'classification'='emerging' THEN 'emerging'
            ELSE 'review'
        END AS status,
        l.report->>'reason', count(*),
        count(*) FILTER (WHERE l.report->'trace' ? 'research'),
        count(*) FILTER (WHERE l.report->'trace' ? 'compare_and_score'),
        count(*) FILTER (WHERE jsonb_typeof(l.report->'scores')='object'),
        CASE WHEN l.decision='publish' THEN l.report END, {METHOD}
        FROM candidates c LEFT JOIN latest l ON l.candidate_id=c.id
        GROUP BY 1,2,7,8 ORDER BY 1,2"""
    ).fetchall()
    counts = dict.fromkeys(
        ("unassessed", "review", "emerging", "rejected", "verified"), 0
    )
    methods = dict.fromkeys(("screening", "model", "memory", "unknown"), 0)
    reasons = {}
    researched = compared = scored = 0
    for status, reason, total, research, compare, scores, stored, method in rows:
        if method:
            methods[method] += total
        if stored is not None and not publishable(stored):
            status, reason, scores = "review", "score audit failed", 0
        counts[status] += total
        if status in ("review", "emerging"):
            reason = reason or "unspecified"
            reasons[reason] = reasons.get(reason, 0) + total
        researched += research
        compared += compare
        scored += scores
    total = sum(counts.values())
    return {
        "candidates": total,
        "assessed": total - counts["unassessed"],
        "latest": counts,
        "methods": methods,
        "research_step": researched,
        "comparison_step": compared,
        "scored": scored,
        "review_reasons": reasons,
    }


if __name__ == "__main__":
    with connect() as db:
        db.execute("SET TRANSACTION READ ONLY")
        print(json.dumps(coverage(db), indent=2))
