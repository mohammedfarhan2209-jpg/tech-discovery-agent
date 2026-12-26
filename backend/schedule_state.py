"""A single local worker owns this private state. Reads never start a job."""

import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

STATE = Path(__file__).resolve().parents[1] / "secrets" / "worker.json"


@contextmanager
def exclusive(path):
    with path.with_suffix(".lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def read_state(path):
    try:
        value = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(value, dict):
        raise TypeError("Invalid worker state")
    return value


def save_state(path, state):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        try:
            json.dump(state, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(stream.name, path)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def status(path=STATE):
    off = {"scheduled": False, "next_scan": None, "worker": None}
    try:
        with path.with_suffix(".lock").open("r") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                state = read_state(path)
                return {
                    "scheduled": True,
                    "next_scan": state.get("next_scan"),
                    "worker": {
                        k: state.get(k)
                        for k in (
                            "phase",
                            "updated",
                            "assessment_due",
                            "backlog",
                            "backlog_due",
                            "batches",
                            "assessed",
                            "deferred",
                        )
                    },
                }
    except (OSError, ValueError, TypeError):
        return off
    return off
