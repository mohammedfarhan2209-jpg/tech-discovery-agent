"""Explicit local brainstorming. Browser reads cannot initiate model work."""

import argparse
from datetime import UTC, datetime
from pathlib import Path

import httpx
from fastapi import HTTPException
from psycopg import Error
from pydantic import BaseModel, ConfigDict, TypeAdapter

from ..db import connect
from ..schedule_state import exclusive, read_state, save_state
from .audit import digest
from .catalog import page
from .model import Local, Proposal
from .policy import suspect

STORE = Path(__file__).resolve().parents[2] / "secrets" / "ideas.json"


class Input(BaseModel):
    title: str
    category: str
    status: str
    summary: str | None


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: tuple[int, int]
    fingerprint: str
    created: datetime
    proposal: Proposal


def fingerprint(rows):
    return digest(
        [
            [r["id"], r["assessment_id"], r["status"], r["title"], r["category"]]
            for r in rows
        ]
    )


def read_entries(path):
    return TypeAdapter(list[Entry]).validate_python(read_state(path).get("entries", []))


def current(db, entries):
    ids = sorted({key for e in entries for key in e.ids})
    if not ids:
        return []
    rows = {r["id"]: r for r in page(db, ids=ids, limit=len(ids))}
    return [
        {"ids": e.ids, "created": e.created, "proposal": e.proposal}
        for e in entries
        if all(k in rows for k in e.ids)
        and fingerprint([rows[k] for k in e.ids]) == e.fingerprint
    ]


def ideas():
    try:
        entries = read_entries(STORE)
        with connect() as db:
            db.execute("SET TRANSACTION READ ONLY")
            return current(db, entries)
    except (Error, OSError, TypeError, ValueError) as exc:
        raise HTTPException(503, "Local ideas unavailable") from exc


def generate(db, ids, model):
    rows = page(db, ids=list(ids))
    if len(rows) != 2 or any(
        r["status"] == "rejected"
        or r["reason"] == "score audit failed"
        or suspect(r["title"])
        for r in rows
    ):
        raise ValueError("Ineligible pair")
    inputs = []
    for row in rows:
        summary = None
        if row["status"] in ("emerging", "verified"):
            summary = db.execute(
                "SELECT report->'finding'->>'explanation' FROM assessments WHERE id=%s",
                (row["assessment_id"],),
            ).fetchone()[0]
            if summary and suspect(summary):
                raise ValueError("Unsafe input")
        inputs.append(
            Input(
                title=row["title"],
                category=row["category"],
                status=row["status"],
                summary=summary,
            )
        )
    now = datetime.now(UTC)
    proposal = model(Proposal, inputs, now)
    if suspect(proposal.model_dump_json()):
        raise ValueError("Invalid response")
    return Entry(
        ids=tuple(r["id"] for r in rows),
        fingerprint=fingerprint(rows),
        created=now,
        proposal=proposal,
    )


def store(path, entry):
    entries = [e for e in read_entries(path) if e.ids != entry.ids]
    save_state(
        path, {"entries": [e.model_dump(mode="json") for e in [entry, *entries][:25]]}
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", type=int, nargs=2)
    ids = parser.parse_args().ids
    if len(set(ids)) != 2 or not all(0 < key < 2**63 for key in ids):
        parser.error("Choose two different candidate IDs.")
    try:
        with exclusive(STORE), connect() as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            if not db.execute("SELECT pg_try_advisory_xact_lock(8391201)").fetchone()[
                0
            ]:
                raise SystemExit("Agent busy. Retry when the batch finishes.")
            entry = generate(db, ids, Local())
            store(STORE, entry)
    except httpx.HTTPError:
        raise SystemExit(
            "Local model unavailable. Check the running model and retry."
        ) from None
    except (Error, OSError, TypeError, ValueError, IndexError, KeyError):
        raise SystemExit(
            "Could not save an idea. Check both candidates, local storage and model output."
        ) from None
    print("Saved locally. Refresh the Ideas page to see the result.")


if __name__ == "__main__":
    main()
