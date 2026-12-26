"""Read-only checks for the local, single-host Compose installation."""

import json
import subprocess
from pathlib import Path

from . import db, worker
from .main import dist

ROOT = Path(__file__).resolve().parents[1]
DATABASE_PORT = {
    "URL": "127.0.0.1",
    "TargetPort": 5432,
    "PublishedPort": 55432,
    "Protocol": "tcp",
}


def compose(*args):
    return subprocess.check_output(
        ["docker", "compose", *args],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=10,
        text=True,
    ).strip()


def database_host():
    """Inspect this project's running container without starting any services."""
    healthy = False
    try:
        info = json.loads(compose("ps", "--format", "json", "database"))
        # Compose versions emit either one JSON object per line or an array.
        if isinstance(info, list):
            (info,) = info
        if not isinstance(info, dict):
            return False, None
        healthy = (
            info.get("Health") == "healthy"
            and info.get("State") == "running"
            and info.get("Publishers") == [DATABASE_PORT]
        )
        usage = compose(
            "exec",
            "-T",
            "database",
            "df",
            "-k",
            "--output=avail",
            "/var/lib/postgresql/data",
        )
        return healthy, int(usage.splitlines()[-1]) // 1024
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return healthy, None


def inspect():
    healthy, pg_free = database_host()
    try:
        free = worker.free_mib()
    except OSError:
        free = None
    checks = {
        "project_space": free is not None and free >= worker.RESERVE_MIB,
        "postgres_space": pg_free is not None and pg_free >= worker.RESERVE_MIB,
        "postgres_healthy_and_loopback": healthy,
        "database_access": db.status() == "ready",
        "dashboard_build": (dist / "index.html").is_file(),
        "local_model_health": worker.ready(),
    }
    return {
        "project_free_mib": free,
        "postgres_free_mib": pg_free,
        "minimum_free_mib": worker.RESERVE_MIB,
        "checks": checks,
        "failed": [name for name, passed in checks.items() if not passed],
    }


if __name__ == "__main__":
    result = inspect()
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result["failed"] else 0)
