"""Recalculate a replayed score from the cited assessment, without full documents."""

import json
from datetime import datetime
from hashlib import sha256

from .policy import (
    Evaluation,
    Finding,
    calculate_scores,
    complete_finding,
    evidence_gaps,
    score_explanation,
)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def citation_hash(data):
    # This checksum detects accidental changes. It is not a signature.
    return digest(
        {
            key: data[key]
            for key in (
                "reason",
                "trace",
                "score_cutoff",
                "threshold",
                "finding",
                "evaluation",
                "evidence",
            )
        }
    )


def recalculate(data):
    if data.get("score_replayed") is not True or data.get(
        "citation_hash"
    ) != citation_hash(data):
        raise ValueError("unchecked or changed citations")
    cutoff = datetime.fromisoformat(data["score_cutoff"])
    threshold = data["threshold"]
    if (
        cutoff.utcoffset() is None
        or type(threshold) is not int
        or not 0 <= threshold <= 100
    ):
        raise ValueError("invalid assessment settings")
    primary, study = data["evidence"]
    if (
        primary["kind"] != "primary"
        or study["kind"] != "study"
        or primary["url"] == study["url"]
    ):
        raise ValueError("missing source pair")
    primary_date = datetime.fromisoformat(primary["date"])
    study_date = datetime.fromisoformat(study["date"])
    if (
        primary_date.utcoffset() is None
        or study_date.utcoffset() is None
        or not primary_date <= study_date <= cutoff
    ):
        raise ValueError("invalid evidence chronology")
    finding = Finding.model_validate(data["finding"])
    evaluation = Evaluation.model_validate(data["evaluation"])
    if (
        not complete_finding(finding)
        or finding.novelty not in {"new", "advance"}
        or evidence_gaps(evaluation)
    ):
        raise ValueError("incomplete assessment")
    scores = calculate_scores(evaluation)
    passed = scores["overall"] >= threshold
    if (
        data["scores"] != scores
        or data["score_explanation"] != score_explanation(evaluation, scores, threshold)
        or data["decision"] != ("publish" if passed else "reject")
        or data["classification"] != ("verified" if passed else "rejected")
        or data["confidence"] != "high"
    ):
        raise ValueError("inconsistent stored score")
    return scores


def publishable(data):
    try:
        if data["decision"] != "publish":
            return False
        recalculate(data)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return False
    return True
