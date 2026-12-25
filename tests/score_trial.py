"""Manual, offline scoring trial with deliberately incomplete evidence."""

from test_intelligence import a, b, now, passages

from backend.intelligence.model import Local
from backend.intelligence.policy import Evaluation, evidence_gaps, quoted, score


def trial():
    docs = [a.model_copy(update={"body": " ".join(passages[:4])}), b]
    evaluation = Local()(Evaluation, docs, now)
    print("Confirmation from study", quoted(evaluation.confirmation, b.body))
    print("Indicators returned", len(evaluation.indicators))
    print(
        "Unsupported citations",
        [
            key
            for key, item in evaluation.indicators.items()
            if not quoted(item.excerpt, docs[item.source].body)
        ],
    )
    print("Evidence gaps", evidence_gaps(evaluation))
    try:
        score(evaluation, docs, "OldChip")
    except ValueError as exc:
        print("Held for review", exc)
        return
    raise AssertionError("Sparse evidence should not yield a score")


if __name__ == "__main__":
    trial()
