"""Replay one score from stored citations or exact local evidence, without inference."""

import argparse
import json
from pathlib import Path

from psycopg import Error

from ..db import connect
from .audit import recalculate
from .policy import Document
from .runner import replay_score


def replay_assessment(db, assessment_id, primary=None, study=None):
    row = db.execute(
        "SELECT decision,report FROM assessments WHERE id=%s", (assessment_id,)
    ).fetchone()
    if row is None:
        raise ValueError("assessment unavailable")
    decision, saved = row
    if decision != saved.get("decision") or not saved.get("scores"):
        raise ValueError("inconsistent or unscored assessment")
    if primary is None and study is None:
        return {
            "assessment_id": assessment_id,
            "decision": decision,
            "scores": recalculate(saved),
            "check": "stored citations",
        }
    if primary is None or study is None:
        raise ValueError("supply both source files")
    if "citation_hash" in saved:
        recalculate(saved)
    docs = [
        Document.model_validate_json(path.read_bytes()) for path in (primary, study)
    ]
    scores = replay_score(saved, docs)
    return {
        "assessment_id": assessment_id,
        "decision": decision,
        "scores": scores,
        "check": "full sources",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assessment_id", type=int)
    parser.add_argument("primary", type=Path, nargs="?")
    parser.add_argument("study", type=Path, nargs="?")
    args = parser.parse_args()
    if (args.primary is None) != (args.study is None):
        parser.error("supply both source files or neither")
    try:
        with connect() as db:
            db.execute("SET TRANSACTION READ ONLY")
            result = replay_assessment(db, args.assessment_id, args.primary, args.study)
    except (Error, OSError, ValueError, KeyError, TypeError, AttributeError):
        raise SystemExit(
            "Replay failed. Check the assessment, recorded cutoff and source files."
        ) from None
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
