"""Offline launcher tests. No installation, Docker changes or source traffic."""

import hashlib
import io
import subprocess
import tarfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from scripts import laptop


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    monkeypatch.setattr(laptop, "ROOT", tmp_path)
    monkeypatch.setattr(laptop, "RUNTIME", tmp_path / ".runtime")
    monkeypatch.setattr(laptop, "check", Mock())
    monkeypatch.setattr(laptop, "output", Mock(return_value=""))
    monkeypatch.setattr(
        laptop.shutil, "disk_usage", lambda _: SimpleNamespace(free=5 * 1024**3)
    )
    monkeypatch.setattr(laptop.subprocess, "run", Mock())
    monkeypatch.setattr("builtins.input", lambda _: "SETUP")
    return tmp_path


def test_reject_remote_docker(monkeypatch):
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setenv("DOCKER_HOST", "tcp://example.invalid")
    with pytest.raises(SystemExit, match="local Docker"):
        laptop.local_engine()


@pytest.mark.parametrize(
    "entry", ["secrets", ".runtime", ".venv", "frontend/node_modules"]
)
def test_existing_installation_untouched(fresh, entry):
    (fresh / entry).mkdir(parents=True)
    with pytest.raises(SystemExit, match="Existing installation"):
        laptop.setup()
    laptop.subprocess.run.assert_not_called()


@pytest.mark.parametrize(
    "resources", [["container"], ["", "tech-discovery-agent_data"]]
)
def test_existing_docker_resources_untouched(fresh, resources):
    laptop.output.side_effect = resources
    with pytest.raises(SystemExit, match="database resources"):
        laptop.setup()
    laptop.subprocess.run.assert_not_called()


def test_cancel_before_download(fresh, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "")
    with pytest.raises(SystemExit, match="Cancelled"):
        laptop.setup()
    laptop.subprocess.run.assert_not_called()


def test_verify_download_before_unpacking(fresh):
    def corrupt(command, **kwargs):
        command[-2].write_bytes(b"truncated")

    laptop.subprocess.run.side_effect = corrupt
    with pytest.raises(SystemExit, match="checksum"):
        laptop.install_runtime()
    assert not list(fresh.iterdir())


def test_local_archive_fixture(fresh, monkeypatch):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as archive:
        server = tarfile.TarInfo(f"{laptop.LLAMA}/llama-server")
        server.mode = 0o755
        archive.addfile(server)
    assets = {"ARCHIVE": buf.getvalue(), "WEIGHTS": b"offline"}
    for name, data in assets.items():
        monkeypatch.setattr(laptop, name, (name, hashlib.sha256(data).hexdigest()))
    laptop.subprocess.run.side_effect = lambda cmd, **kw: cmd[-2].write_bytes(
        assets[cmd[-1]]
    )
    laptop.install_runtime()
    assert (laptop.RUNTIME / "model.gguf").read_bytes() == b"offline"
    assert (laptop.RUNTIME / laptop.LLAMA / "llama-server").is_file()
    assert not (laptop.RUNTIME / "runtime.tar.gz").exists()


def test_new_install_order_and_no_scan(fresh, monkeypatch):
    monkeypatch.setattr(laptop, "install_runtime", Mock())
    (fresh / "migrations").mkdir()
    for name in ("002.sql", "003.sql"):
        (fresh / "migrations" / name).touch()
    laptop.setup()
    calls = laptop.subprocess.run.call_args_list
    assert [
        Path(c.kwargs["stdin"].name).name for c in calls if "stdin" in c.kwargs
    ] == ["002.sql", "003.sql"]
    assert calls[-4].args[0] == ["sh", "bootstrap.sh"]
    assert "--require-hashes" in calls[1].args[0]
    assert all("backend.worker" not in c.args[0] for c in calls)


@pytest.fixture
def installed(fresh, monkeypatch):
    monkeypatch.setattr(laptop, "PYTHON", fresh / "python")
    laptop.PYTHON.touch()
    (fresh / "frontend/dist").mkdir(parents=True)
    (fresh / "frontend/dist/index.html").touch()
    monkeypatch.setattr(laptop, "local_engine", Mock())
    monkeypatch.setattr(laptop.socket, "socket", MagicMock())
    laptop.output.return_value = "existing"
    laptop.subprocess.run.return_value.returncode = 0
    monkeypatch.setattr(laptop, "wait_ready", Mock())
    commands = []

    @contextmanager
    def service(command, **env):
        commands.append((command, env))
        yield Mock(poll=lambda: 0)

    monkeypatch.setattr(laptop, "child", service)
    return commands


def test_start_dashboard_only(installed, monkeypatch):
    monkeypatch.setenv("TDA_SCHEDULE_ENABLED", "1")
    laptop.output.side_effect = ["existing", ""]
    with pytest.raises(SystemExit, match="service stopped"):
        laptop.start(False)
    assert len(installed) == 1
    command, env = installed[0]
    assert "uvicorn" in command and "127.0.0.1" in command
    assert env["CODEX_PREVIEW_HOST"] == ""
    assert laptop.subprocess.run.call_args_list[0].args[0] == [
        "docker",
        "compose",
        "start",
        "database",
    ]


def test_live_requires_explicit_confirmation(installed):
    with pytest.raises(SystemExit, match="Cancelled"):
        laptop.start(True)
    assert not installed


def test_preflight_failure_prevents_worker(installed, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "SCAN")
    laptop.subprocess.run.side_effect = [
        SimpleNamespace(returncode=0),
        None,
        subprocess.CalledProcessError(1, "preflight"),
    ]
    with pytest.raises(subprocess.CalledProcessError):
        laptop.start(True)
    assert len(installed) == 1 and installed[0][0] == ["sh", "scripts/local-model.sh"]


def test_worker_only_after_preflight_and_web(installed, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "SCAN")
    with pytest.raises(SystemExit, match="service stopped"):
        laptop.start(True)
    assert laptop.subprocess.run.call_args.args[0][-1] == "backend.preflight"
    assert "uvicorn" in installed[1][0]
    command, env = installed[2]
    assert command[-2:] == ["backend.worker", "--run"]
    assert env == {"TDA_SCHEDULE_ENABLED": "1", "TDA_INTERVAL_HOURS": "6"}


def test_backlog_requires_explicit_activation(installed, monkeypatch):
    with pytest.raises(SystemExit, match="Cancelled"):
        laptop.start(True, backlog=True)
    assert not installed
    monkeypatch.setattr("builtins.input", lambda _: "SCAN")
    with pytest.raises(SystemExit, match="service stopped"):
        laptop.start(True, backlog=True)
    assert installed[-1][0][-2:] == ["--run", "--backlog"]
