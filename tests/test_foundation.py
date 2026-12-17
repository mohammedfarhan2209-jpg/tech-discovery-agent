import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from backend.db import evidence
from backend.graph import Evidence, build_graph
from backend.main import Settings, app

client = TestClient(app, base_url="http://localhost")


@pytest.mark.parametrize(
    "case,outcome",
    [
        ("supported", "Ready for analysis"),
        ("missing", "Defer"),
        ("conflict", "Review conflict"),
    ],
)
def test_path(case, outcome):
    r = client.get("/api/simulation/" + case)
    assert r.json() == {
        "decision": outcome,
        "attempts": 2,
        "trace": ["Find original source", "Find independent evidence", outcome],
    }


def test_syndication():
    graph = build_graph(lambda _: Evidence(origin="lab", kind="corroboration"))
    result = graph.invoke(
        {
            "evidence": [Evidence(origin="lab", kind="primary")],
            "attempts": 0,
            "trace": [],
            "decision": "",
        }
    )
    assert result["attempts"] == 2 and result["decision"] == "Defer"


def test_controls():
    r = client.get("/api/health")
    assert r.json()["schedule"] is False and not r.json()["inference"]
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert client.get("/", headers={"Host": "external.invalid"}).status_code == 400
    assert client.get("/api/simulation/bad").status_code == 422
    assert client.post("/api/health").status_code == 405
    with pytest.raises(ValidationError):
        Settings(threshold=101)


def test_schema():
    sql = str(CreateTable(evidence).compile(dialect=postgresql.dialect()))
    assert "VECTOR" in sql and "UNIQUE (source_id, external_id)" in sql
