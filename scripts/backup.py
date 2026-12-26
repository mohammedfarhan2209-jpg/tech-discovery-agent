"""Create a local database backup and prove it restores without touching the source."""

import hashlib
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.db import connect

ROOT = Path(__file__).resolve().parents[1]
TABLES = (
    "schema_versions",
    "sources",
    "evidence",
    "scan_runs",
    "scan_results",
    "source_state",
    "candidates",
    "candidate_keys",
    "observations",
    "research_checkpoints",
    "assessments",
)


def run(*args, **kwargs):
    return subprocess.run(
        args, check=True, cwd=ROOT, stdout=subprocess.PIPE, **kwargs
    ).stdout.strip()


def fingerprint(container, *target):
    # Stable order, same server image and output settings. Keep row contents private.
    queries = [
        f"""SELECT '{name}', count(*), md5(coalesce(string_agg(md5(row_to_json(t)::text),
            '' ORDER BY md5(row_to_json(t)::text)),'')) FROM public.{name} t;"""
        for name in TABLES
    ]
    queries.append("""SELECT 'sequence',sequencename,last_value FROM pg_sequences
                       WHERE schemaname='public' ORDER BY sequencename;
        SELECT 'grant',table_name,privilege_type FROM information_schema.role_table_grants
        WHERE grantee='discovery_app' ORDER BY table_name,privilege_type;
        SELECT 'connect',has_database_privilege('discovery_app','discovery','CONNECT'),
               has_database_privilege('public','discovery','CONNECT');
        SELECT 'usage',sequencename,has_sequence_privilege('discovery_app',sequencename,'USAGE')
        FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename;""")
    return run(
        "docker",
        "exec",
        "-i",
        container,
        "psql",
        *target,
        "-XAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "postgres",
        "-d",
        "discovery",
        input="\n".join(queries).encode(),
    )


def verify(archive, container, expected):
    # An isolated cluster in a private directory. No TCP or source data directory.
    def execute(*args, **kwargs):
        return run("docker", "exec", "-i", "-u", "postgres", container, *args, **kwargs)

    directory = execute("mktemp", "-d", "/dev/shm/tda-restore.XXXXXXXX").decode()
    if not re.fullmatch(r"/dev/shm/tda-restore\.[a-zA-Z0-9]{8}", directory):
        raise ValueError("Unexpected temporary location")
    data = directory + "/data"
    target = ("-h", directory, "-p", "55439", "-U", "postgres")
    ctl = ("pg_ctl", "-D", data, "-l", directory + "/log", "-w")
    started = False
    try:
        execute(
            "initdb",
            "-D",
            data,
            "--no-sync",
            "--wal-segsize=1",
            "--auth-local=trust",
            "--auth-host=reject",
        )
        execute(
            *ctl, "-o", f"-k {directory} -p 55439 -h '' -c shared_buffers=8MB", "start"
        )
        started = True
        execute(
            "psql",
            *target,
            "-X",
            "-d",
            "postgres",
            "-c",
            "CREATE ROLE discovery_app NOLOGIN",
        )
        with archive.open("rb") as stream:
            execute(
                "pg_restore",
                *target,
                "--exit-on-error",
                "--create",
                "-d",
                "postgres",
                stdin=stream,
            )
        if fingerprint(container, *target) != expected:
            raise RuntimeError("Restore mismatch")
        execute(*ctl, "restart")
        if fingerprint(container, *target) != expected:
            raise RuntimeError("Restart mismatch")
    finally:
        if started:
            execute(*ctl, "stop")
        execute("rm", "-rf", "--", directory)


def backup():
    source = run("docker", "compose", "ps", "-q", "database").decode()
    if not source or "\n" in source:
        raise RuntimeError("Expected one running project database")
    available = (
        int(
            run(
                "docker", "exec", source, "df", "-k", "--output=avail", "/dev/shm"
            ).splitlines()[-1]
        )
        * 1024
    )
    folder = ROOT / "secrets" / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        archive = Path(temp) / "snapshot.dump"
        with connect() as db:
            if not db.execute("SELECT pg_try_advisory_xact_lock(8391201)").fetchone()[
                0
            ]:
                raise RuntimeError("Scan or assessment running")
            size = db.execute("SELECT pg_database_size(current_database())").fetchone()[
                0
            ]
            if available < 40 * 1024**2 + 2 * size:
                raise RuntimeError(
                    "Insufficient temporary memory for the restore drill"
                )
            expected = fingerprint(source)
            with archive.open("xb") as stream:
                subprocess.run(
                    [
                        "docker",
                        "exec",
                        source,
                        "pg_dump",
                        "-Fc",
                        "-U",
                        "postgres",
                        "-d",
                        "discovery",
                    ],
                    check=True,
                    stdout=stream,
                )
        verify(archive, source, expected)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
        destination = folder / f"discovery-{stamp}.dump"
        with archive.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        # Link only an already verified archive and never replace a prior backup.
        os.link(archive, destination)
        print(
            f"Restore and restart matched {len(TABLES)} tables, sequences and access checks."
        )
        print(destination.relative_to(ROOT), checksum)


if __name__ == "__main__":
    os.umask(0o077)
    backup()
