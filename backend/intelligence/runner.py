"""Run one bounded batch. Publish is a database decision only."""

import argparse
import json
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from functools import partial
from xml.etree.ElementTree import ParseError

import httpx
from psycopg.types.json import Jsonb

from ..db import connect
from ..discovery.model import paper_id
from ..discovery.network import MAX_ATTEMPTS, Deferred, Fetch
from ..main import settings
from .agent import assess, stop
from .audit import citation_hash, digest, recalculate
from .launches import assess_launch, pending_launches
from .memory import recall
from .model import Local
from .policy import (
    Evaluation,
    Finding,
    classification,
    preflight,
    score_explanation,
    selectable_passages,
)
from .queue import REPORT_VERSION, pending
from .research import followup, primary
from .software import compare_release, maintenance

# Version 4 reports used the current extraction contract, before it was
# versioned separately from the research and scoring rules.
FINDING_VERSION = 4


def report_evidence(docs):
    return [
        {**d.model_dump(mode="json", exclude={"body"}), "body_hash": digest(d.body)}
        for d in docs
    ]


def report(result, threshold=75):
    data = {
        k: v for k, v in result.items() if k not in ("docs", "evaluation", "finding")
    }
    for name in ("evaluation", "finding"):
        if name in result:
            data[name] = result[name].model_dump(mode="json")
    data["evidence"] = report_evidence(result.get("docs", []))
    if "scores" in result:
        data["score_explanation"] = score_explanation(
            result["evaluation"], result["scores"], threshold
        )
    data["classification"] = classification(result)
    # Keep a source sentence for ordinary review without promoting a model claim.
    if (
        data["classification"] == "review"
        and data.get("reason") == "no independent replication"
        and len(result.get("docs", [])) == 1
        and result.get("finding")
    ):
        primary_doc = result["docs"][0]
        quote = result["finding"].support
        if (
            primary_doc.kind == "primary"
            and len(quote) >= 16
            and any(quote == text for _, text in selectable_passages(primary_doc.body))
        ):
            data["preliminary"] = {"quote": quote, "url": primary_doc.url}
    data["confidence"] = "high" if result.get("scores") else "insufficient"
    return data


def replay_score(saved, docs, cutoff=None):
    """Recheck a scored report against its two original sources, offline."""
    if len(docs) != 2 or saved.get("evidence") != report_evidence(docs):
        raise ValueError("source mismatch")
    if "score_cutoff" in saved:
        recorded = datetime.fromisoformat(saved["score_cutoff"])
        if cutoff is not None and cutoff != recorded:
            raise ValueError("cutoff mismatch")
        cutoff = recorded
    if cutoff is None or cutoff.utcoffset() is None:
        raise ValueError("original aware cutoff required")
    finding = Finding.model_validate(saved["finding"])
    evaluation = Evaluation.model_validate(saved["evaluation"])
    threshold = saved["threshold"]
    if type(threshold) is not int or not 0 <= threshold <= 100:
        raise ValueError("invalid threshold")
    outputs = {Finding: finding, Evaluation: evaluation}
    result = assess(
        docs[0],
        lambda _: docs[1:],
        lambda schema, *_: outputs[schema],
        cutoff,
        threshold,
    )
    if "scores" not in result:
        raise ValueError("evidence no longer qualifies")
    replayed = report(result, threshold)
    for key in (
        "scores",
        "decision",
        "reason",
        "classification",
        "score_explanation",
        "confidence",
        "trace",
    ):
        if saved.get(key) != replayed[key]:
            raise ValueError("score replay mismatch")
    return replayed["scores"]


def checked_report(result, threshold, cutoff):
    """Fail closed before persisting a scored decision, including rejection."""
    data = report(result, threshold)
    if "scores" in data or data["decision"] == "publish":
        if "scores" not in data or "evaluation" not in data:
            raise ValueError("missing scored evidence")
        data.update(threshold=threshold, score_cutoff=cutoff.isoformat())
        stored = json.loads(json.dumps(data, allow_nan=False))
        replay_score(stored, result["docs"], cutoff)
        stored["score_replayed"] = True
        stored["citation_hash"] = citation_hash(stored)
        recalculate(stored)
        return stored
    return data


class Tools:
    def __init__(self, db, client, rows=()):
        self.db = db
        self.client = client
        self.fetchers = {}
        self.started = set()
        self.release_page = None
        self.paper_feed = None
        ids = list(
            dict.fromkeys(
                identifier
                for _, source, _, _, url, *_ in rows
                if source == "arxiv" and (identifier := paper_id(url))
            )
        )
        # Never combine two version requests for the same work. An unpinned
        # lookup could otherwise silently receive the explicitly pinned version.
        bases = {identifier.partition("v")[0] for identifier in ids}
        self.paper_ids = ids if 2 <= len(ids) <= 5 and len(ids) == len(bases) else []

    def can_start(self, source, url=None):
        # Reserve a primary request and both possible searches before inference.
        # Retries still consume the existing budget.
        papers = self.fetchers.get("papers")
        needs_paper = (
            source == "arxiv"
            or (source == "crossref" and url is not None)
            or (source == "hn" and url and paper_id(url))
        )
        if needs_paper and papers is not None and "arxiv" not in self.started:
            return False
        cached = self.paper_feed is not None and url and paper_id(url) in self.paper_ids
        return (
            not needs_paper
            or papers is None
            or MAX_ATTEMPTS["papers"] - papers.count >= (2 if cached else 3)
        )

    def __call__(self, name, path):
        prefix = "/api/query?id_list="
        grouped = (
            name == "papers"
            and path.startswith(prefix)
            and path[len(prefix) :] in self.paper_ids
        )
        if grouped:
            if self.paper_feed is not None:
                return self.paper_feed
            path = prefix + ",".join(self.paper_ids)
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
            if grouped:
                self.paper_feed = data
            if release_list:
                self.release_page = data
            return data
        except Deferred:
            self.started.discard(source)
            raise


def analyze(row, tools, model, now, threshold, previous=None, *, memory=None):
    doc = primary(row, tools, cutoff=now)
    if (
        row[0] == "crossref"
        and previous
        and previous.get("primary_lookup") == "arxiv_doi_match"
        and (not doc or doc.kind != "primary")
    ):
        # A missing or mismatched lookup must not erase an earlier analysis.
        raise Deferred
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
    primary_hash = digest(doc.model_dump(mode="json"))
    recalled = None

    def infer(schema, docs, cutoff):
        nonlocal recalled
        if schema is Finding:
            if memory is not None:
                match = memory(primary_hash, model.provider, FINDING_VERSION, cutoff)
                if match:
                    try:
                        cached = Finding.model_validate(match[1])
                    except ValueError:
                        pass
                    else:
                        recalled = match[0]
                        return cached
            elif (
                history.get("finding_version", history.get("version"))
                == FINDING_VERSION
                and history.get("provider") == model.provider
                and history.get("finding")
                and history.get("primary_hash") == primary_hash
            ):
                return Finding.model_validate(history["finding"])
        return model(schema, docs, cutoff)

    audit = {}
    result = assess(
        doc, lambda p: followup(p, tools, audit, cutoff=now), infer, now, threshold
    )
    if row[0] == "crossref":
        if doc.kind == "primary":
            result["primary_lookup"] = "arxiv_doi_match"
        elif result.get("reason") == "metadata only":
            result["primary_lookup"] = "crossref_metadata"
    if audit:
        result["replication_search"] = audit
    if comparison:
        result["release_comparison"] = comparison
    result["primary_hash"] = primary_hash
    if recalled is not None:
        result["recalled_from"] = recalled
    return result


def batch(
    provider,
    limit=1,
    source=None,
    signals_only=False,
    *,
    connection=None,
    fresh_only=False,
    launches_only=False,
):
    if not 1 <= limit <= 5:
        raise ValueError
    with (
        connect() if connection is None else nullcontext(connection) as db,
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
        rows = (
            pending_launches(db, limit, fresh_only)
            if launches_only
            else pending(db, limit, source, signals_only, fresh_only)
        )
        tools = Tools(db, client, rows)
        assessed = 0
        for cid, *row, previous in rows:
            if not launches_only and not tools.can_start(row[0], row[3]):
                print(
                    json.dumps(
                        {
                            "id": cid,
                            "deferred": "paper request budget or cooldown",
                            "calls": 0,
                        }
                    ),
                    flush=True,
                )
                continue
            model = Local(provider)
            now = datetime.now(UTC)
            try:
                if launches_only:
                    result = assess_launch(row, tools, model, now)
                else:
                    result = analyze(
                        row,
                        tools,
                        model,
                        now,
                        settings.threshold,
                        previous=previous,
                        memory=partial(recall, db, cid)
                        if previous is not None
                        else None,
                    )
                data = checked_report(result, settings.threshold, now)
            except (
                httpx.HTTPError,
                Deferred,
                ValueError,
                KeyError,
                IndexError,
                AttributeError,
                OverflowError,
                TypeError,
                ParseError,
            ) as err:
                # An outage is not a new verdict. Keep the previous assessment visible.
                print(
                    json.dumps(
                        {
                            "id": cid,
                            "deferred": type(err).__name__,
                            "calls": model.calls,
                        }
                    ),
                    flush=True,
                )
                if isinstance(err, httpx.ConnectError):
                    break
                continue
            data.update(
                provider=provider,
                threshold=settings.threshold,
                version=REPORT_VERSION,
                finding_version=FINDING_VERSION,
                model_calls=model.calls,
            )
            db.execute(
                """INSERT INTO assessments(candidate_id,input_hash,decision,report)
                VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (
                    cid,
                    digest(
                        [
                            row,
                            {
                                k: v
                                for k, v in data.items()
                                if k
                                not in {
                                    "score_cutoff",
                                    "citation_hash",
                                    "recalled_from",
                                }
                            },
                            now.date(),
                        ]
                    ),
                    data["decision"],
                    Jsonb(data),
                ),
            )
            assessed += 1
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

        return {"assessed": assessed, "deferred": len(rows) - assessed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("ollama", "llama"), default="llama")
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--source", choices=("github", "arxiv", "hn", "crossref"))
    parser.add_argument(
        "--signals-only",
        action="store_true",
        help="Recheck only eligible emerging signals",
    )
    args = parser.parse_args()
    batch(args.provider, args.limit, args.source, args.signals_only)
