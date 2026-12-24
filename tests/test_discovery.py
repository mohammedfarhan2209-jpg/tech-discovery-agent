import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from backend.discovery.engine import schedule_due
from backend.discovery.model import canonical, category, lead
from backend.discovery.network import Deferred, Fetch
from backend.discovery.sources import arxiv, crossref, github, hn

NOW = datetime.now(UTC)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "https://user@evil.com",
        "http://127.0.0.1",
        "https://localhost",
        "http://a.com:80",
        "https://a.com/\n",
    ],
)
def test_bad_link(url):
    with pytest.raises(ValueError):
        canonical(url)


def test_keys():
    title = "Quantum battery with a new material"
    a = lead("a", title, "https://example.org/a?utm_medium=social#ref", NOW)
    b = lead("b", title.upper(), "https://example.org/b", NOW)
    assert a.url == "https://example.org/a"
    assert a.fingerprints()[1] == b.fingerprints()[1]
    assert category(title) == "Quantum"
    with pytest.raises(ValueError):
        lead("a", title, a.url, NOW + timedelta(days=3))


def test_clock():
    assert schedule_due(NOW, None, 6)
    assert not schedule_due(NOW, NOW, 6)
    assert schedule_due(NOW, NOW - timedelta(days=1), 6)


def test_arxiv():
    data = b"<rss><channel><item><title>New model</title><link>https://arxiv.org/abs/2610.12345</link><pubDate>Wed, 01 Jan 2025 00:00:00 GMT</pubDate></item></channel></rss>"
    state = {}
    assert len(list(arxiv(lambda path: data, state))) == 2
    assert state["rotation"] == 1
    with pytest.raises(ValueError):
        list(arxiv(lambda path: b"<!DOCTYPE x>", {}))


def test_hn_incremental():
    calls = []

    def get(path, cache):
        calls.append(path)
        return json.dumps(
            [4]
            if "newstories" in path
            else {
                "type": "story",
                "url": "https://example.org",
                "title": "test",
                "time": 100,
            }
        )

    state = {}
    assert len(list(hn(get, state))) == 1
    assert list(hn(get, state)) == []
    assert len(calls) == 3


def test_crossref_dates():
    works = [
        {
            "DOI": "10.1234/test",
            "title": ["Study"],
            "published": {"date-parts": [parts]},
        }
        for parts in ([2020], [2020, 1, 1], [2999, 1, 1])
    ]
    assert (
        len(list(crossref(lambda path: json.dumps({"message": {"items": works}}), {})))
        == 1
    )


def test_github():
    repos = [{"id": 1, "full_name": "org/name", "created_at": "2025-01-01T00:00:00Z"}]

    def get(path):
        return json.dumps({"items": repos} if "search" in path else [{"draft": True}])

    assert next(iter(github(get, {}))).title == "org/name"


def test_fetch(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _: None)
    responses = iter([503, 200, 304, 429])

    def respond(request):
        code = next(responses)
        if code == 304:
            assert request.headers["if-none-match"] == '"v1"'
        return httpx.Response(
            code,
            headers={"ETag": '"v1"', "Retry-After": "4500"}
            if code == 429
            else {"ETag": '"v1"'},
            content=b"test",
        )

    pauses = []
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        fetch = Fetch("arxiv", {}, client, pauses.append)
        assert fetch("/x") == b"test"
        assert fetch("/x") is None
        with pytest.raises(Deferred):
            fetch("/x")
        assert pauses == [4500] and fetch.count == 4


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(302, headers={"Location": "http://localhost"}),
        httpx.Response(200, content=b"x" * 4000001),
    ],
)
def test_fetch_guard(reply):
    with (
        httpx.Client(transport=httpx.MockTransport(lambda _: reply)) as client,
        pytest.raises((ValueError, httpx.HTTPStatusError)),
    ):
        Fetch("hn", {}, client, print)("/x")


def test_worker_disabled():
    from backend.discovery.engine import worker_tick

    assert worker_tick(execute=lambda: pytest.fail("unexpected scan")) is None


def test_bibliographic_match():
    from backend.discovery.sources import publication_matches

    candidate = lead(
        "10.1234/paper",
        "Study",
        "https://doi.org/10.1234/paper",
        datetime(2020, 1, 1, tzinfo=UTC),
    )
    work = {
        "title": ["Study"],
        "DOI": candidate.key,
        "published": {"date-parts": [[2020, 1, 1]]},
    }

    def fetch(path, cache):
        assert path == "/works/10.1234%2Fpaper"
        return json.dumps({"message": work})

    assert publication_matches(fetch, candidate)
    work["title"] = ["Different study"]
    assert not publication_matches(fetch, candidate)


def test_paper_alias_preserves_original_link_and_matches_exact_version():
    paper = lead("a", "Research", "https://arxiv.org/abs/2501.10001v1", NOW)
    link = "https://arxiv.org/pdf/2501.10001v1.pdf"
    story = lead("b", "Headline", link, NOW)
    other = lead("c", "Another", link.replace("v1", "v2"), NOW)
    assert story.url == link
    assert paper.fingerprints()[0] in story.fingerprints()
    assert set(other.fingerprints()).isdisjoint(story.fingerprints())
