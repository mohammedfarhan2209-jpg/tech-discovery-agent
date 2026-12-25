"""Phase 3 acceptance checks using fixed, synthetic source documents."""

from unittest.mock import Mock

import pytest
from test_intelligence import a, b, evaluate, finding, now, passages, run, xml

from backend.intelligence import queue
from backend.intelligence.agent import assess
from backend.intelligence.audit import publishable, recalculate
from backend.intelligence.replay import replay_assessment
from backend.intelligence.runner import analyze, checked_report


@pytest.mark.parametrize("threshold,decision", [(75, "publish"), (76, "reject")])
def test_reproduce_from_source_lookup_through_saved_citations(threshold, decision):
    row = ("arxiv", "2501.10001v1", a.title, a.url, a.date)
    get = Mock(side_effect=[xml(a), xml(b)])
    model = Mock(side_effect=[finding, evaluate()])
    result = analyze(row, get, model, now, threshold)
    data = checked_report(result, threshold, now)
    assert data["decision"] == decision
    assert data["score_replayed"]
    db = Mock()
    db.execute.return_value.fetchone.return_value = (decision, data)
    check = replay_assessment(db, 1)
    assert check["check"] == "stored citations"
    assert check["scores"] == dict.fromkeys(
        ("opportunity", "impact", "future_potential", "overall"), 75
    )
    assert publishable(data) == (decision == "publish")
    assert get.call_count == model.call_count == 2


@pytest.mark.parametrize(
    "change",
    [
        {"change": "novel"},
        {"support": passages[1]},
        {"support": passages[0][:-1]},
        {"novelty": "unknown"},
    ],
)
def test_replication_does_not_replace_a_substantive_primary(change):
    infer = Mock(return_value=finding.model_copy(update=change))
    result = assess(a, lambda _: [b], infer, now)
    assert result["decision"] == "review" and "scores" not in result
    infer.assert_called_once()


def test_new_version_with_changed_authors_not_independent():
    duplicate = b.model_copy(update={"url": a.url[:-1] + "2"})
    assert run(studies=[duplicate])["reason"] == "no independent replication"


@pytest.mark.parametrize(
    "field",
    [
        "citation",
        "threshold",
        "cutoff",
        "primary",
        "unsupported",
        "arithmetic",
        "explanation",
        "reason",
        "decision",
        "unchecked",
    ],
)
def test_changed_reports_cannot_be_verified(field):
    saved = checked_report(run(), 75, now)
    if field == "citation":
        saved["evaluation"]["indicators"]["scale"]["excerpt"] = "An invented sentence."
    elif field == "threshold":
        saved["threshold"] = 10
    elif field == "cutoff":
        saved["score_cutoff"] = a.date.isoformat()
    elif field == "primary":
        saved["evidence"][0]["url"] = b.url
    elif field == "unsupported":
        del saved["evaluation"]["indicators"]["replication"]
    elif field == "arithmetic":
        saved["scores"]["opportunity"] = 100
    elif field == "explanation":
        saved["score_explanation"]["margin"] = 99
    elif field == "reason":
        saved["reason"] = "Different justification"
    elif field == "decision":
        saved["decision"] = "reject"
    else:
        del saved["score_replayed"]
    assert not publishable(saved)
    with pytest.raises(ValueError):
        recalculate(saved)


def test_invalid_records_do_not_hide_next_verified_item(monkeypatch):
    valid = checked_report(run(), 75, now)
    page = Mock(
        side_effect=[
            [{"id": 1, "stored_report": {"decision": "publish"}}],
            [{"id": 2, "stored_report": valid}],
        ]
    )
    monkeypatch.setattr(queue, "_page", page)
    assert queue.list_reports(None, "verified", 1, 0) == [{"id": 2}]
    assert page.call_args.args[-1] == 1
