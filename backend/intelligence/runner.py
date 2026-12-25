"""Run one bounded batch. Publish is a database decision only."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from xml.etree.ElementTree import ParseError

import httpx
from psycopg.types.json import Jsonb

from ..db import connect
from ..discovery.network import Deferred, Fetch
from ..main import settings
from .agent import assess, stop
from .model import Local
from .policy import Finding, classification, preflight, score_explanation
from .queue import pending
from .research import followup, primary
from .software import compare_release, maintenance


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def report(result, threshold=75):
    data = {
        k: v for k, v in result.items() if k not in ("docs", "evaluation", "finding")
    }
    for name in ("evaluation", "finding"):
        if name in result:
            data[name] = result[name].model_dump(mode="json")
    data["evidence"] = [
        {**d.model_dump(mode="json", exclude={"body"}), "body_hash": digest(d.body)}
        for d in result.get("docs", [])
    ]
    if "scores" in result:
        data["score_explanation"] = score_explanation(
            result["evaluation"], result["scores"], threshold
        )
    data["classification"] = classification(result)
    data["confidence"] = "high" if result.get("scores") else "insufficient"
    return data


class Tools:
    def __init__(self, db, client):
        self.db = db
        self.client = client
        self.fetchers = {}
        self.started = set()
        self.release_page = None

    def __call__(self, name, path):
        release_list = (
            name == "github" and path == "/repos/ollama/ollama/releases?per_page=20"
        )
        if release_list and self.release_page is not None:
            return self.release_page
        source = "arxiv" if name == "papers" else name
        if source not in self.started:
            ready = self.db.execute(
                """SELECT coalesce(greatest(s.resume_at,c.available_at)<=now(),true)
            FROM source_state s LEFT JOIN research_checkpoints c ON s.name=c.source WHERE s.name=%s""",
                (source,),
            ).fetchone()
            if not ready or not ready[0]:
                raise Deferred
            self.started.add(source)

        def pause(seconds):
            delay = timedelta(seconds=min(seconds, 31536000))
            self.db.execute(
                """INSERT INTO research_checkpoints VALUES(%s,now()+%s)
            ON CONFLICT(source) DO UPDATE SET available_at=greatest(excluded.available_at,research_checkpoints.available_at)""",
                (source, delay),
            )
            self.db.execute(
                "UPDATE source_state SET resume_at=greatest(resume_at,now()+%s) WHERE name=%s",
                (delay, source),
            )

        pause(900 if name == "github" else 60)
        if name not in self.fetchers:
            self.fetchers[name] = Fetch(name, {}, self.client, pause)
        try:
            data = self.fetchers[name](path, cache=False)
            if release_list:
                self.release_page = data
            return data
        except Deferred:
            self.started.discard(source)
            raise


def analyze(row, tools, model, now, threshold, previous=None):
    doc = primary(row, tools)
    if not doc:
        return stop("no supported primary source")
    comparison = None
    if row[0] == "github" and doc.kind == "primary" and not preflight(doc, now):
        if maintenance(doc.body):
            return {**stop("routine maintenance", "reject"), "docs": [doc]}
        comparison = compare_release(doc, tools)
        if comparison and comparison["repeated_lines"] == comparison["current_lines"]:
            return {
                **stop("repeated release notes"),
                "docs": [doc],
                "release_comparison": comparison,
            }
        if comparison and comparison["maintenance_only_delta"]:
            return {
                **stop("only maintenance changes since baseline", "reject"),
                "docs": [doc],
                "release_comparison": comparison,
            }
        if comparison:
            lines = doc.body.splitlines()
            doc = doc.model_copy(
                update={
                    "body": "\n".join(lines[i] for i in comparison["new_line_indices"])
                }
            )
    history = previous or {}

    def infer(schema, docs, cutoff):
        if (
            schema is Finding
            and history.get("version") == 2
            and history.get("provider") == model.provider
            and history.get("finding")
            and history.get("primary_hash") == digest(doc.model_dump(mode="json"))
        ):
            return Finding.model_validate(history["finding"])
        return model(schema, docs, cutoff)

    audit = {}
    result = assess(doc, lambda p: followup(p, tools, audit), infer, now, threshold)
    if audit:
        result["replication_search"] = audit
    if comparison:
        result["release_comparison"] = comparison
    result["primary_hash"] = digest(doc.model_dump(mode="json"))
    return result


def batch(provider, limit=1, source=None):
    if not 1 <= limit <= 5:
        raise ValueError
    with (
        connect() as db,
        httpx.Client(
            timeout=15,
            headers={
                "User-Agent": "TechDiscoveryAgent/0.3",
                "Accept-Encoding": "identity",
            },
        ) as client,
    ):
        db.autocommit = True
        if not db.execute("SELECT pg_try_advisory_lock(8391201)").fetchone()[0]:
            raise RuntimeError("scan in progress")
        tools = Tools(db, client)
        for cid, *row, previous in pending(db, limit, source):
            model = Local(provider)
            now = datetime.now(UTC)
            try:
                result = analyze(row, tools, model, now, settings.threshold, previous)
            except (
                httpx.HTTPError,
                Deferred,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                ParseError,
            ) as err:
                # An outage is not a new verdict. Keep the previous assessment visible.
                print(
                    json.dumps({"id": cid, "deferred": type(err).__name__}), flush=True
                )
                if isinstance(err, httpx.ConnectError):
                    break
                continue
            data = report(result, settings.threshold)
            data.update(
                provider=provider,
                threshold=settings.threshold,
                version=2,
                model_calls=model.calls,
            )
            db.execute(
                """INSERT INTO assessments(candidate_id,input_hash,decision,report)
                VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (cid, digest([row, data, now.date()]), data["decision"], Jsonb(data)),
            )
            print(
                json.dumps(
                    {
                        "id": cid,
                        "decision": data["decision"],
                        "classification": data["classification"],
                        "reason": data["reason"],
                        "calls": model.calls,
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("ollama", "llama"), default="llama")
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--source", choices=("github", "arxiv", "hn", "crossref"))
    args = parser.parse_args()
    batch(args.provider, args.limit, args.source)
