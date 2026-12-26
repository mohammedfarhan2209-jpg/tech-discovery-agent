"""Offline regression suite. All network responses and model calls are fixtures."""

from datetime import timedelta
from unittest.mock import Mock

import httpx
import pytest
from evaluation import cases, execute, summarize
from fastapi.testclient import TestClient
from model_evaluation import confusion, probe, records
from test_intelligence import a, b, crowded, feed, finding, now, xml

from backend.discovery.network import Fetch
from backend.intelligence.research import followup, primary
from backend.intelligence.runner import analyze
from backend.main import app


@pytest.mark.parametrize("case", cases(), ids=lambda c: c.key)
def test_verification_contract(case):
    result = execute(case)
    assert result["actual"] == case.expected
    assert result["published"] == (case.expected == "verified")
    assert not result["unsupported"] and not result["invalid_quotes"]


def test_metrics_count_regressions_in_both_directions():
    assert confusion([(True, True), (True, False), (False, True), (False, False)]) == {
        "tp": 1,
        "fp": 1,
        "tn": 1,
        "fn": 1,
    }
    good = execute(cases()[0])
    metrics = summarize(
        [dict(good, expected="review"), dict(good, key="miss", published=False)]
    )
    assert metrics["misses"] == ["miss"] and metrics["false_positives"] == ["threshold"]
    assert not metrics["accuracy"]


def test_future_results_excluded_before_duplicate_filter_and_audit():
    future = b.model_copy(
        update={
            "date": now + timedelta(microseconds=1),
            "body": "We could not reproduce TestChip results.",
        }
    )
    audit = {}
    assert followup(a, lambda *_: feed(future, b), audit, cutoff=now) == [b]
    assert audit == {"searches": 1, "named_claims": 1, "unique_versions_screened": 1}


def test_future_results_cannot_cause_second_lookup():
    future = b.model_copy(update={"date": now + timedelta(seconds=1)})
    get = Mock(side_effect=[xml(a), feed(future, *crowded()[:7])])
    result = analyze(
        ("arxiv", a.url, a.title, a.url, a.date),
        get,
        Mock(return_value=finding),
        now,
        75,
    )
    assert result["replication_search"] == {
        "searches": 1,
        "named_claims": 0,
        "unique_versions_screened": 7,
    }
    assert get.call_count == 2


def test_model_probe_flags_future_claim_and_ungrounded_quote():
    draft = finding.model_copy(
        update={
            "support": "An invented sentence about the study.",
            "application": "In 2027 this later became widely used.",
        }
    )
    row = probe(a, Mock(return_value=draft))
    assert row["unmatched"] == 1 and not row["unsupported"]
    assert row["flags"] == ["future year", "retrospective language"]


def test_pinned_input_cannot_be_changed(tmp_path):
    (tmp_path / "1810.04805v1.json").write_text(a.model_dump_json())
    with pytest.raises(ValueError, match="Incorrect frozen record"):
        list(records(tmp_path))


@pytest.mark.parametrize(
    "link", ["http://localhost/", "https://example.invalid/", "//example.invalid/path"]
)
def test_untrusted_story_url_is_never_fetched(link):
    get = Mock(side_effect=AssertionError("Unexpected request"))
    assert primary(("hn", "1", "News", link, now), get) is None
    get.assert_not_called()


def test_provider_transport_never_follows_redirects():
    requests = []

    def respond(request):
        requests.append(request.url.host)
        return httpx.Response(302, headers={"Location": "https://example.invalid/"})

    with httpx.Client(
        transport=httpx.MockTransport(respond), follow_redirects=True
    ) as client:
        transport = Fetch("papers", {}, client, lambda _: None)
        with pytest.raises(ValueError):
            transport("//example.invalid/")
        with pytest.raises(httpx.HTTPStatusError):
            transport("/api/query")
    assert requests == ["export.arxiv.org"]


@pytest.mark.parametrize(
    "route", ["/api/discovery/status", "/api/history/1", "/api/intelligence/verified"]
)
def test_public_host_and_writes_refused(route):
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get(route, headers={"Host": "example.invalid"}).status_code == 400
        assert client.post(route, json={}).status_code == 405


@pytest.mark.parametrize("missing", ["Not applicable.", "not reported", "unspecified"])
def test_missing_limitations_are_not_complete_evidence(missing):
    from backend.intelligence.agent import assess

    draft = finding.model_copy(update={"limitation": missing})
    infer = Mock(return_value=draft)
    result = assess(a, lambda _: [b], infer, now)
    assert result["reason"] == "incomplete comparison" and "scores" not in result
    infer.assert_called_once()


@pytest.mark.parametrize(
    "when",
    [
        now + timedelta(seconds=1),
        a.date - timedelta(seconds=1),
        now.replace(tzinfo=None),
    ],
)
def test_replay_checks_timestamps_even_with_matching_checksum(when):
    from test_intelligence import run

    from backend.intelligence.audit import citation_hash, publishable
    from backend.intelligence.runner import checked_report

    saved = checked_report(run(), 75, now)
    saved["evidence"][1]["date"] = when.isoformat()
    saved["citation_hash"] = citation_hash(saved)
    assert not publishable(saved)


@pytest.mark.parametrize(
    ("body", "baseline", "expected"),
    [
        (
            "The client now lists authors and fixes two typos in the manual.",
            "previous client",
            "review",
        ),
        ("We plan to test a new cache design next year.", "previous cache", "review"),
        (
            "The tool did not improve throughput over the previous release.",
            "previous release",
            "review",
        ),
        (
            "The new engine now supports offline image processing.",
            "OldEngine",
            "emerging",
        ),
        (
            "The cache uses a shared buffer. It reduced latency by 18% compared with SimpleCache.",
            "SimpleCache",
            "emerging",
        ),
    ],
)
def test_generic_sources_need_more_than_model_novelty(body, baseline, expected):
    from backend.intelligence.agent import assess
    from backend.intelligence.policy import classification

    doc = a.model_copy(update={"url": "https://example.org/research", "body": body})
    draft = finding.model_copy(
        update={"support": body.split(". ")[0].rstrip(".") + ".", "baseline": baseline}
    )
    result = assess(doc, lambda _: [], Mock(return_value=draft), now)
    assert classification(result) == expected
