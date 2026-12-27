from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.intelligence import catalog
from backend.main import app

client = TestClient(app, base_url="http://localhost")


@pytest.mark.parametrize(
    "decision,classification,status",
    [
        (None, None, "pending"),
        ("reject", "emerging", "rejected"),
        ("review", "emerging", "emerging"),
        ("review", "verified", "review"),
        ("publish", "verified", "review"),
    ],
)
def test_summary_excludes_report_and_fails_closed(decision, classification, status):
    result = catalog.summarize(
        {
            "decision": decision,
            "classification": classification,
            "publication": {"private": "hidden"},
            "reason": "sample",
        }
    )
    assert result == {
        "reason": "score audit failed" if decision == "publish" else "sample",
        "status": status,
    }


@pytest.mark.parametrize(
    "query", ["limit=0", "limit=101", "after=-1", "after=9223372036854775808"]
)
def test_invalid_cursor(query):
    assert client.get("/api/candidates?" + query).status_code == 422


@pytest.mark.parametrize("route", ["/api/candidates", "/api/discovery/status"])
def test_no_generation_endpoint(route):
    assert client.post(route, json={"ids": [1, 2]}).status_code == 405


def test_storage_failure_redacted(monkeypatch):
    monkeypatch.setattr(catalog, "connect", Mock(side_effect=OSError("private")))
    result = client.get("/api/candidates")
    assert result.status_code == 503 and "private" not in result.text


def test_ideas_retired():
    assert client.get("/api/ideas").status_code == 404
