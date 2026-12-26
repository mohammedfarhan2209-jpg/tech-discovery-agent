import json
import subprocess
from unittest.mock import MagicMock, Mock

import psycopg
import pytest

from backend import db, preflight, worker

HEALTHY = {
    "Health": "healthy",
    "State": "running",
    "Publishers": [preflight.DATABASE_PORT],
}


@pytest.mark.parametrize("info", [HEALTHY, [HEALTHY]])
def test_compose_snapshot(monkeypatch, info):
    compose = Mock(side_effect=[json.dumps(info), "Avail\n262144"])
    monkeypatch.setattr(preflight, "compose", compose)
    assert preflight.database_host() == (True, 256)
    assert compose.call_args_list[0].args == ("ps", "--format", "json", "database")
    assert compose.call_args_list[1].args[:4] == ("exec", "-T", "database", "df")


@pytest.mark.parametrize(
    "info",
    [
        [HEALTHY, HEALTHY],
        [],
        {**HEALTHY, "Health": "starting"},
        {**HEALTHY, "State": "exited"},
        {**HEALTHY, "Publishers": [preflight.DATABASE_PORT, {"URL": "::"}]},
        {**HEALTHY, "Publishers": [{**preflight.DATABASE_PORT, "URL": "0.0.0.0"}]},
    ],
)
def test_require_one_healthy_isolated_database(monkeypatch, info):
    monkeypatch.setattr(
        preflight, "compose", Mock(side_effect=[json.dumps(info), "Avail\n999999"])
    )
    assert not preflight.database_host()[0]


@pytest.mark.parametrize(
    "error", [FileNotFoundError(), subprocess.TimeoutExpired("docker", 10), "invalid"]
)
def test_docker_unavailable(monkeypatch, error):
    monkeypatch.setattr(preflight, "compose", Mock(side_effect=[error]))
    assert preflight.database_host() == (False, None)


def test_capacity_checked_independently_and_model_stays_off(tmp_path, monkeypatch):
    monkeypatch.setattr(preflight, "dist", tmp_path)
    monkeypatch.setattr(db, "status", lambda: "ready")
    monkeypatch.setattr(worker, "ready", lambda: False)
    monkeypatch.setattr(worker, "free_mib", lambda: worker.RESERVE_MIB)
    monkeypatch.setattr(
        preflight, "database_host", lambda: (True, worker.RESERVE_MIB - 1)
    )
    assert preflight.inspect()["failed"] == [
        "postgres_space",
        "dashboard_build",
        "local_model_health",
    ]
    (tmp_path / "index.html").write_text("test")
    monkeypatch.setattr(worker, "ready", lambda: True)
    monkeypatch.setattr(preflight, "database_host", lambda: (True, worker.RESERVE_MIB))
    assert preflight.inspect()["failed"] == []
    monkeypatch.setattr(worker, "free_mib", lambda: worker.RESERVE_MIB - 1)
    assert preflight.inspect()["failed"] == ["project_space"]


def test_missing_migration_or_wrong_permissions_fail_closed(monkeypatch):
    session = MagicMock()
    session.__enter__.return_value = session
    monkeypatch.setattr(db, "connect", lambda: session)
    session.execute.side_effect = [None, psycopg.errors.UndefinedTable("private")]
    assert db.status() == "unavailable"
    assert session.execute.call_args_list[0].args == ("SET TRANSACTION READ ONLY",)
    session.execute.side_effect = None
    session.execute.return_value.fetchone.return_value = (False,)
    assert db.status() == "unavailable"
