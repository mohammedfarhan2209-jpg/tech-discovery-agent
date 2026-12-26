from datetime import UTC, datetime, timedelta
from threading import Event
from unittest.mock import MagicMock, Mock

import pytest

from backend import worker
from backend.schedule_state import exclusive, read_state, save_state, status

NOW = datetime(2026, 1, 1, tzinfo=UTC)
RUN = (8, NOW, NOW + timedelta(minutes=1), "complete")


def connection(*results):
    db = MagicMock()
    db.execute.return_value.fetchone.side_effect = results
    return db


def test_off_by_default_no_lock_no_connection(monkeypatch, tmp_path):
    monkeypatch.delenv("TDA_SCHEDULE_ENABLED", raising=False)
    path = tmp_path / "worker.json"
    with pytest.raises(SystemExit, match="off"):
        worker.run(Event(), path)
    assert not list(tmp_path.iterdir())


def test_lock_and_recovery(tmp_path):
    path = tmp_path / "worker.json"
    assert not status(path)["scheduled"]
    with exclusive(path):
        save_state(path, {"phase": "scanning", "private": "must stay local"})
        assert (
            status(path)["scheduled"] and status(path)["worker"]["phase"] == "scanning"
        )
        assert "private" not in status(path)["worker"]
        with pytest.raises(BlockingIOError), exclusive(path):
            pytest.fail("second worker entered lock")
    assert not status(path)["scheduled"]
    assert read_state(path)["phase"] == "scanning"
    assert path.stat().st_mode & 0o077 == 0


def test_low_disk_prevents_database_and_source_access(tmp_path, monkeypatch):
    path = tmp_path / "worker.json"
    monkeypatch.setattr(worker, "free_mib", lambda: worker.RESERVE_MIB - 1)
    monkeypatch.setattr(
        worker, "connect", lambda: pytest.fail("unexpected database access")
    )
    assert worker.tick(path) == "low_disk"
    assert read_state(path)["phase"] == "low_disk"


def test_recover_after_database_failure(tmp_path, monkeypatch):
    path = tmp_path / "worker.json"
    monkeypatch.setattr(worker, "free_mib", lambda: worker.RESERVE_MIB)
    db = connection((True,), (NOW,), (False,))
    db.__enter__.return_value = db
    monkeypatch.setattr(
        worker, "connect", Mock(side_effect=[OSError("private error"), db])
    )
    assert worker.tick(path) == "error"
    assert "private error" not in path.read_text()
    assert worker.tick(path) == "busy"


def test_incompatible_database_stops_before_scan(tmp_path, monkeypatch):
    path = tmp_path / "worker.json"
    db = connection((False,))
    db.__enter__.return_value = db
    monkeypatch.setattr(worker, "free_mib", lambda: worker.RESERVE_MIB)
    monkeypatch.setattr(worker, "connect", lambda: db)
    monkeypatch.setattr(worker, "step", lambda *_: pytest.fail("worker started"))
    assert worker.tick(path) == "error"
    assert read_state(path)["phase"] == "error"


@pytest.mark.parametrize(
    "prior", [None, (1, NOW - timedelta(days=7), NOW - timedelta(days=7), "complete")]
)
def test_bounded_run_across_restarts(tmp_path, prior):
    path = tmp_path / "worker.json"

    def save(state):
        save_state(path, state)

    scan = Mock(return_value={"run": 8})
    assess = Mock(return_value={"assessed": 4, "deferred": 1})
    db = connection((True,), prior, RUN)
    assert worker.step(db, {}, save, NOW, scan=scan, assess=assess) == "cooldown"
    scan.assert_called_once_with(connection=db)

    def restart(minutes, ready):
        db = connection((True,), RUN)
        return worker.step(
            db,
            read_state(path),
            save,
            NOW + timedelta(minutes=minutes),
            scan=scan,
            assess=assess,
            model_ready=lambda: ready,
        )

    assert restart(15, True) == "cooldown"
    assert restart(16, False) == "model_unavailable"
    assess.assert_not_called()
    assert restart(21, True) == "partial"
    assert restart(22, True) == "partial"
    assert read_state(path)["assessed"] == 4
    assert assess.call_count == scan.call_count == 1
    assert assess.call_args.kwargs["limit"] == 5


def test_crash_cannot_replay_partial_batch(tmp_path):
    path = tmp_path / "worker.json"

    def save(state):
        save_state(path, state)

    state = {"run": 8, "assessment_due": NOW.isoformat()}
    assess = Mock(side_effect=RuntimeError("crash"))

    def attempt(current):
        return worker.step(
            connection((True,), RUN),
            current,
            save,
            NOW + timedelta(minutes=17),
            assess=assess,
            model_ready=lambda: True,
        )

    with pytest.raises(RuntimeError):
        attempt(state)
    assert attempt(read_state(path)) == "interrupted"
    assert assess.call_count == 1


def test_manual_scan_supersedes_scheduled_assessment():
    state = {"run": 7, "assessment_due": NOW.isoformat()}
    assess = Mock()
    assert (
        worker.step(
            connection((True,), RUN),
            state,
            Mock(),
            NOW + timedelta(minutes=20),
            assess=assess,
        )
        == "waiting"
    )
    assess.assert_not_called()
    assert state["assessment_due"] is None


def test_failed_scan_does_not_trigger_inference():
    state = {}
    failed = (*RUN[:3], "failed")
    assess = Mock()
    assert (
        worker.step(
            connection((True,), None, failed),
            state,
            Mock(),
            NOW,
            scan=Mock(return_value={"run": 8}),
            assess=assess,
        )
        == "scan_failed"
    )
    assert (
        worker.step(
            connection((True,), failed),
            state,
            Mock(),
            NOW + timedelta(minutes=30),
            assess=assess,
        )
        == "scan_failed"
    )
    assess.assert_not_called()


def test_foreground_loop_is_exclusive_and_stops_cleanly(monkeypatch, tmp_path):
    path = tmp_path / "worker.json"
    stop = Mock()
    phases = iter(("model_unavailable", "waiting"))

    def fake_tick(file):
        assert file == path and status(file)["scheduled"]
        return next(phases)

    monkeypatch.setenv("TDA_SCHEDULE_ENABLED", "1")
    monkeypatch.setattr(worker, "tick", fake_tick)
    stop.is_set.side_effect = [False, False, True]
    worker.run(stop, path)
    assert [x.args[0] for x in stop.wait.call_args_list] == [300, 60]
    assert not status(path)["scheduled"]
