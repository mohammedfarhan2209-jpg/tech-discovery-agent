import re
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from test_intelligence import a, evaluate, finding, now, xml

from backend.discovery.model import lead
from backend.discovery.sources import arxiv
from backend.intelligence.memory import decision_label, family_pattern, milestone
from backend.intelligence.runner import FINDING_VERSION, analyze
from backend.main import app

BASE = "https://arxiv.org/abs/2501.10001"
TITLE = "An identical long title across several revisions of a paper"


@pytest.mark.parametrize(
    "first,second",
    [
        (BASE, BASE + "v1"),
        (BASE + "v1", BASE + "v2"),
        (BASE + "v1", BASE + "0v1"),
        ("https://doi.org/10.1000/one", "https://doi.org/10.1000/two"),
        (
            "https://github.com/org/pkg/releases/tag/v1",
            "https://github.com/org/pkg/releases/tag/v2",
        ),
    ],
)
def test_shared_title_is_not_identity(first, second):
    left = lead("a", TITLE, first, now)
    right = lead("b", TITLE, second, now)
    assert set(left.fingerprints()).isdisjoint(right.fingerprints())


def test_paper_family_is_strict():
    pattern = family_pattern(BASE + "v2")
    for alternate in [
        BASE,
        BASE + "v1",
        "https://arxiv.org/pdf/2501.10001v2.pdf",
        "https://doi.org/10.48550/arXiv.2501.10001v4",
    ]:
        assert re.fullmatch(pattern, alternate)
        assert milestone(alternate).startswith("arXiv 2501.10001")
    for unrelated in [
        BASE + "0",
        BASE + "v0",
        BASE + ".pdf",
        BASE.replace("arxiv.org", "x.arxiv.org"),
    ]:
        assert not re.fullmatch(pattern, unrelated)


def test_release_family_is_strict():
    root = "https://github.com/a.b/c/releases/tag/"
    assert not family_pattern(root + "v1")
    root = "https://github.com/org/lib.js/releases/tag/"
    pattern = family_pattern(root + "v1.2")
    assert re.fullmatch(pattern, root + "v1.1")
    assert not re.fullmatch(pattern, root.replace("lib.js", "libxjs") + "v1.1")
    assert not family_pattern(root + "v1?ref=unknown")


def test_replace_feed_requires_explicit_version():
    data = (
        "<rss><channel>"
        + "".join(
            f"<item><title>{TITLE}</title><announce_type>replace</announce_type>"
            f"<link>{BASE}{version}</link><pubDate>Wed, 01 Jan 2025 00:00:00 GMT</pubDate></item>"
            for version in ("", "v0", "v2")
        )
        + "</channel></rss>"
    ).encode()
    assert {x.url for x in arxiv(lambda _: data, {})} == {BASE + "v2"}


def test_recalled_primary_cannot_replace_independent_evidence():
    from test_intelligence import b

    row = ("arxiv", "id", a.title, a.url, a.date)
    memory = Mock(return_value=(38, finding.model_dump()))
    model = Mock(provider="llama", return_value=evaluate())
    missing = analyze(
        row, Mock(side_effect=[xml(a), b"<feed/>"]), model, now, 75, memory=memory
    )
    assert missing["recalled_from"] == 38
    assert missing["decision"] == "review" and "scores" not in missing
    memory.assert_called_once_with(
        missing["primary_hash"], "llama", FINDING_VERSION, now
    )
    model.assert_not_called()
    confirmed = analyze(
        row, Mock(side_effect=[xml(a), xml(b)]), model, now, 75, memory=memory
    )
    assert confirmed["decision"] == "publish"
    assert model.call_count == 1


def test_bad_cache_record_runs_new_extraction():
    row = ("arxiv", "id", a.title, a.url, a.date)
    model = Mock(provider="llama", return_value=finding)
    result = analyze(
        row,
        Mock(side_effect=[xml(a), b"<feed/>"]),
        model,
        now,
        75,
        memory=Mock(return_value=(42, {"invalid": True})),
    )
    assert "recalled_from" not in result
    assert model.call_count == 1


def test_history_no_unchecked_publication():
    assert decision_label("publish", {"classification": "verified"}) == "audit failed"
    assert decision_label("review", {"classification": "verified"}) == "review"


def test_history_is_read_only_and_handles_storage_failure(monkeypatch):
    from backend.intelligence import memory

    monkeypatch.setattr(memory, "connect", Mock(side_effect=OSError("private detail")))
    client = TestClient(app, base_url="http://localhost")
    for value in ("0", "-1", "abc", str(2**63)):
        assert client.get("/api/history/" + value).status_code == 422
    assert client.post("/api/history/1").status_code == 405
    result = client.get("/api/history/1")
    assert result.status_code == 503 and "private" not in result.text
