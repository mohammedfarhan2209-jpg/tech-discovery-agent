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
from .research import followup, primary


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def report(result):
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
    data["confidence"] = "high" if result.get("scores") else "insufficient"
    return data


class Tools:
    def __init__(self, db, client):
        self.db = db
        self.client = client
        self.fetchers = {}
        self.started = set()

    def __call__(self, name, path):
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
            return self.fetchers[name](path, cache=False)
        except Deferred:
            self.started.discard(source)
            raise


def analyze(row, tools, model, now, threshold):
    doc = primary(row, tools)
    if not doc:
        return stop("no supported primary source")
    return assess(doc, lambda p: followup(p, tools), model, now, threshold)


def batch(provider, limit=1):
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
        rows = db.execute(
            """SELECT * FROM (SELECT DISTINCT ON (c.id) c.id,o.source,o.external_id,o.title,o.url,o.event_time
        FROM candidates c JOIN observations o ON o.candidate_id=c.id
        WHERE NOT EXISTS (SELECT 1 FROM assessments a WHERE a.candidate_id=c.id
          AND (a.decision!='review' OR a.evaluated_at>now()-interval '24 hours'))
        ORDER BY c.id, CASE o.source WHEN 'arxiv' THEN 0 WHEN 'github' THEN 1 ELSE 2 END
        ) eligible ORDER BY (SELECT max(evaluated_at) FROM assessments a WHERE a.candidate_id=eligible.id) NULLS FIRST, id LIMIT %s""",
            (limit,),
        ).fetchall()
        for cid, *row in rows:
            model = Local(provider)
            now = datetime.now(UTC)
            try:
                result = analyze(row, tools, model, now, settings.threshold)
            except (
                httpx.HTTPError,
                Deferred,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                ParseError,
            ) as err:
                result = stop(type(err).__name__)
            data = report(result)
            data.update(
                provider=provider,
                threshold=settings.threshold,
                version=1,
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
                        "reason": data["reason"],
                        "calls": model.calls,
                    }
                ),
                flush=True,
            )
            if data["reason"] in ("ConnectError", "Deferred"):
                break


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("ollama", "llama"), default="llama")
    parser.add_argument("--limit", type=int, default=1)
    args = parser.parse_args()
    batch(args.provider, args.limit)
