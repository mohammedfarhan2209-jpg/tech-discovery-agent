"""Single-user Linux / WSL launcher. Run with Python 3.12 from the project root."""

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from contextlib import ExitStack, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv/bin/python"
RUNTIME = ROOT / ".runtime"
LLAMA = "llama-b13689"
ARCHIVE = (
    (
        "https://github.com/ggml-org/llama.cpp/releases/download/b13689/"
        "llama-b13689-bin-ubuntu-x64.tar.gz"
    ),
    "f84fd92b0566fde76df8951272fa713927506731fb66cfcd00d5c975467a668f",
)
WEIGHTS = (
    (
        "https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/"
        "d7f544eead698dbd1f15126ef60b45a1e1933222/Qwen3-1.7B-Q4_K_M.gguf"
    ),
    "b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897",
)
DASHBOARD = "http://127.0.0.1:8011"
MODEL = "http://127.0.0.1:18081"
COMPOSE = ("docker", "compose")


def output(*args):
    return subprocess.check_output(args, text=True, timeout=15).strip()


def local_engine():
    host = os.getenv("DOCKER_HOST")
    if os.getenv("DOCKER_CONTEXT") or not host:
        host = output(
            "docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"
        )
    if not host.startswith("unix:///"):
        raise SystemExit("Select a local Docker engine with a Unix socket.")
    if any(os.getenv(k) for k in ("COMPOSE_PROJECT_NAME", "COMPOSE_FILE")):
        raise SystemExit("Unset Compose overrides before using the laptop launcher.")


def check():
    if sys.platform != "linux" or platform.machine() != "x86_64":
        raise SystemExit("Use x86-64 Linux or Ubuntu in WSL 2.")
    if str(ROOT).startswith("/mnt/") and str(ROOT)[6:7] == "/":
        raise SystemExit(
            "Keep this checkout in your Linux home directory for file privacy."
        )
    if sys.version_info[:2] != (3, 12) or not importlib.util.find_spec("ensurepip"):
        raise SystemExit("Use Python 3.12 with python3.12-venv.")
    missing = [
        name
        for name in ("node", "npm", "docker", "curl", "openssl", "sha256sum")
        if not shutil.which(name)
    ]
    if missing:
        raise SystemExit("Missing tools: " + ", ".join(missing))
    if (
        output(
            "node", "-p", "process.platform + ':' + process.versions.node.split('.')[0]"
        )
        != "linux:24"
    ):
        raise SystemExit("Use Linux Node.js 24 with npm inside this environment.")
    local_engine()
    output(*COMPOSE, "version")
    output("docker", "info", "--format", "{{.ServerVersion}}")
    print(
        "Tools and Docker are available. Project disk free: "
        f"{shutil.disk_usage(ROOT).free // 1024**2} MiB.",
        flush=True,
    )


def fresh_database():
    if any(
        os.path.lexists(ROOT / name)
        for name in ("secrets", ".venv", "frontend/node_modules", ".runtime")
    ):
        raise SystemExit(
            "Existing installation found. Use start or inspect the partial installation."
        )
    if output(*COMPOSE, "ps", "-a", "-q", "database") or output(
        "docker",
        "volume",
        "ls",
        "-q",
        "--filter",
        "name=^tech-discovery-agent_(data|dbkeys)$",
    ):
        raise SystemExit("Existing database resources found. No setup changes made.")


def download(asset, path):
    url, expected = asset
    subprocess.run(
        [
            "curl",
            "--disable",
            "--fail",
            "--location",
            "--proto",
            "=https",
            "--proto-redir",
            "=https",
            "--retry",
            "2",
            "--output",
            path,
            url,
        ],
        check=True,
    )
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise SystemExit("Download checksum mismatch. Setup stopped.")


def install_runtime():
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".runtime-stage-") as tmp:
        staging = Path(tmp)
        archive = staging / "runtime.tar.gz"
        download(ARCHIVE, archive)
        download(WEIGHTS, staging / "model.gguf")
        with tarfile.open(archive, "r:gz") as bundle:
            bundle.extractall(staging, filter="data")
        archive.unlink()
        if not os.access(staging / LLAMA / "llama-server", os.X_OK):
            raise SystemExit("Missing llama-server in the checked archive.")
        staging.rename(RUNTIME)


def setup():
    check()
    fresh_database()
    if shutil.disk_usage(ROOT).free < 4 * 1024**3:
        raise SystemExit("Allow 4 GiB free for setup plus storage for Docker.")
    if (
        input(
            "Download dependencies and Qwen3, create private local database passwords, "
            "start PostgreSQL and apply migrations 001–003 on this new machine? Type SETUP: "
        )
        != "SETUP"
    ):
        raise SystemExit("Cancelled before installation.")
    install_runtime()
    subprocess.run([sys.executable, "-m", "venv", ".venv"], check=True)
    subprocess.run(
        [
            PYTHON,
            "-m",
            "pip",
            "install",
            "--require-hashes",
            "--only-binary=:all:",
            "-r",
            "requirements.lock",
        ],
        check=True,
    )
    subprocess.run(
        ["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
        cwd="frontend",
        check=True,
    )
    subprocess.run(["npm", "run", "build"], cwd="frontend", check=True)
    subprocess.run(["sh", "bootstrap.sh"], check=True)
    for name in ("002.sql", "003.sql"):
        with (ROOT / "migrations" / name).open("rb") as source:
            subprocess.run(
                [
                    *COMPOSE,
                    "exec",
                    "-T",
                    "database",
                    "psql",
                    "-X",
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-U",
                    "postgres",
                    "-d",
                    "discovery",
                ],
                stdin=source,
                check=True,
            )
    verify_database()
    print(
        "Setup complete. Open the empty dashboard with python3 scripts/laptop.py start"
    )


def verify_database():
    subprocess.run(
        [
            PYTHON,
            "-c",
            "from backend.db import status; raise SystemExit(0 if status() == 'ready' else 1)",
        ],
        check=True,
    )


@contextmanager
def child(command, **env):
    process = subprocess.Popen(
        command, env={**os.environ, **env}, start_new_session=True
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=330 if "backend.worker" in command else 15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def wait_ready(process, url, key, expected):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(120):
        if process.poll() is not None:
            raise SystemExit("A local service exited during startup.")
        try:
            with client.open(url, timeout=2) as response:
                if json.load(response).get(key) == expected:
                    return
        except (OSError, ValueError):
            pass
        time.sleep(0.5)
    raise SystemExit("Local service did not become ready.")


def start(live, *, backlog=False):
    local_engine()
    if not PYTHON.is_file() or not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("The project environment or dashboard build is missing.")
    if not output(*COMPOSE, "ps", "-a", "-q", "database"):
        raise SystemExit("No project database found. Check the installation.")
    for port in (8011, 18081) if live else (8011,):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", port))
    if (
        live
        and input(
            "Scan Hacker News and public GitHub metadata for launches every six hours and process up to 16 batches of five "
            "with at least 20 minutes between batches while running? Type SCAN: "
            if backlog
            else "Check Hacker News and public GitHub metadata for launches when due and assess up to five leads "
            "every six hours while this window is open? Type SCAN: "
        )
        != "SCAN"
    ):
        raise SystemExit("Cancelled before starting services.")
    if not output(*COMPOSE, "ps", "-q", "database"):
        subprocess.run([*COMPOSE, "start", "database"], check=True)
    for _ in range(40):
        if (
            subprocess.run(
                [
                    *COMPOSE,
                    "exec",
                    "-T",
                    "database",
                    "pg_isready",
                    "-q",
                    "-U",
                    "postgres",
                    "-d",
                    "discovery",
                ],
                check=False,
                timeout=10,
            ).returncode
            == 0
        ):
            break
        time.sleep(1)
    else:
        raise SystemExit("PostgreSQL did not become ready.")
    verify_database()
    with ExitStack() as stack:
        processes = []
        if live:
            runtime = os.environ.get("TDA_RUNTIME_DIR") or str(RUNTIME)
            model = stack.enter_context(
                child(["sh", "scripts/local-model.sh"], TDA_RUNTIME_DIR=runtime)
            )
            processes.append(model)
            wait_ready(model, MODEL + "/health", "status", "ok")
            subprocess.run([PYTHON, "-m", "backend.preflight"], check=True)
        web = stack.enter_context(
            child(
                [
                    PYTHON,
                    "-m",
                    "uvicorn",
                    "backend.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8011",
                    "--no-proxy-headers",
                    "--no-access-log",
                ],
                CODEX_PREVIEW_HOST="",
            )
        )
        processes.append(web)
        wait_ready(web, DASHBOARD + "/api/health", "database", "ready")
        if live:
            processes.append(
                stack.enter_context(
                    child(
                        [PYTHON, "-m", "backend.worker", "--run"]
                        + (["--backlog"] if backlog else []),
                        TDA_SCHEDULE_ENABLED="1",
                        TDA_INTERVAL_HOURS="6",
                    )
                )
            )
        print(f"Open {DASHBOARD} on this computer. Press Ctrl+C to stop.", flush=True)
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        raise SystemExit("A service stopped. Check its output before restarting.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "setup", "start", "live"])
    parser.add_argument(
        "--backlog",
        action="store_true",
        help="Opt in to extra assessment batches during live operation",
    )
    args = parser.parse_args()
    if args.backlog and args.action != "live":
        parser.error("--backlog requires live")
    os.chdir(ROOT)
    os.umask(0o077)
    if args.action == "check":
        check()
    elif args.action == "setup":
        setup()
    else:
        signal.signal(signal.SIGTERM, signal.default_int_handler)
        signal.signal(signal.SIGHUP, signal.default_int_handler)
        start(args.action == "live", backlog=args.backlog)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped. The database is retained.")
    except (OSError, EOFError, subprocess.SubprocessError, tarfile.TarError) as error:
        raise SystemExit(
            f"Launcher stopped ({type(error).__name__}). Check the preceding step."
        ) from None
