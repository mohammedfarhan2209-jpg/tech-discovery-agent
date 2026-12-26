"""Offline local-model benchmark. Supply the four pinned, private primary records."""

import argparse
import json
import re
import resource
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter

from historical_smoke import CASES as PAPERS
from signal_trial import CASES as SIGNALS

from backend.intelligence.agent import assess
from backend.intelligence.model import Local
from backend.intelligence.policy import Document, classification, quoted

# Hash the exact private inputs, including the UTC cutoff, authors and version.
PINS = {
    "1810.04805v1": (
        "4a283e375742ba85bbf603571de2bfb0a67c50dbe94215ea694323d94db0fa4c",
        r"\bBERT\b",
    ),
    "1512.03385v1": (
        "39966ab048dce48fddac4b966ba22ed596d6e1738395ba1e143c783602588a82",
        r"\bResNets?\b",
    ),
    "1706.03762v1": (
        "6558d5ba1bd09765a96ff89dd183f3b23d4217f3af568cea577ae74a28dfc570",
        r"\bTransformers?\b",
    ),
    "2005.14165v1": (
        "1fd9c34ff1763edd69777519e7e4d63e4a7cc65529028b623f2f87f20114612b",
        r"\bGPT-?3\b",
    ),
}


def records(folder):
    if set(PAPERS) != set(PINS):
        raise ValueError("Incomplete reference set")
    for key, (title, day) in PAPERS.items():
        raw = (folder / f"{key}.json").read_bytes()
        digest, name = PINS[key]
        doc = Document.model_validate_json(raw)
        if (
            sha256(raw).hexdigest() != digest
            or doc.date.date() != day
            or doc.title != title
            or doc.url != "https://arxiv.org/abs/" + key
        ):
            raise ValueError("Incorrect frozen record " + key)
        doc = doc.model_copy(update={"kind": "primary"})
        yield key, True, doc, "historical"
        # The local inference adapter omits URLs. Retain the arXiv evidence rules.
        yield (
            key,
            True,
            doc.model_copy(
                update={
                    "authors": ["Example Team"],
                    "title": "Anonymous research report",
                    "body": re.sub(name, "SystemAlpha", doc.body, flags=re.IGNORECASE),
                }
            ),
            "masked",
        )
    for i, (name, label, body) in enumerate(SIGNALS):
        yield (
            name,
            label == "advance",
            Document(
                kind="primary",
                url=f"https://example.org/trial/{i}",
                title=name,
                authors=["Example Team"],
                date=datetime(2025, 1, 1, tzinfo=UTC),
                body=body,
            ),
            "synthetic",
        )


def probe(doc, model, verbose=False):
    """Do not provide studies, later observations or previous model findings."""
    flags = []
    citations = []

    def infer(schema, docs, cutoff):
        if docs != [doc] or cutoff != doc.date:
            raise AssertionError("Unexpected model context")
        finding = model(schema, docs, cutoff)
        summary = finding.model_dump_json()
        if verbose:
            print(summary, flush=True)
        if finding.support != "unknown":
            citations.append(quoted(finding.support, doc.body))
        years = {int(x) for x in re.findall(r"\b(?:19|20)\d{2}\b", summary)}
        if any(y > cutoff.year for y in years):
            flags.append("future year")
        if re.search(
            r"\b(?:since then|went on to|later became|now widely|subsequently)\b",
            summary,
            re.IGNORECASE,
        ):
            flags.append("retrospective language")
        return finding

    start = perf_counter()
    result = assess(doc, lambda _: [], infer, doc.date)
    return {
        "observed": classification(result),
        "reason": result["reason"],
        "unsupported": result["decision"] == "publish" or "scores" in result,
        "citations": len(citations),
        "unmatched": citations.count(False),
        "flags": flags,
        "seconds": round(perf_counter() - start, 3),
    }


def confusion(pairs):
    return {
        key: pairs.count(pair)
        for key, pair in (
            ("tp", (True, True)),
            ("fp", (False, True)),
            ("fn", (True, False)),
            ("tn", (False, False)),
        )
    }


def run(folder, verbose=False):
    trials = list(records(folder))
    rows = []
    for key, expected, doc, group in trials:
        row = dict(
            key=key,
            group=group,
            expected_signal=expected,
            **probe(doc, Local(), verbose),
        )
        rows.append(row)
        print(json.dumps(row), flush=True)
    regular = [r for r in rows if r["group"] != "masked"]
    decisions = {r["key"]: r["observed"] for r in regular}
    metrics = {
        "signal_matrix": confusion(
            [(r["expected_signal"], r["observed"] == "emerging") for r in regular]
        ),
        "changed_when_masked": [
            r["key"]
            for r in rows
            if r["group"] == "masked" and r["observed"] != decisions[r["key"]]
        ],
        "hindsight_flags": [r["key"] for r in rows if r["flags"]],
        "unsupported": sum(r["unsupported"] for r in rows),
        "citations": sum(r["citations"] for r in rows),
        "unmatched": sum(r["unmatched"] for r in rows),
        "median_seconds": round(median(r["seconds"] for r in rows), 3),
        "max_seconds": max(r["seconds"] for r in rows),
        "client_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    print(json.dumps(metrics))
    if metrics["unsupported"] or metrics["unmatched"]:
        raise SystemExit("Unsafe result")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print private findings for local hindsight review",
    )
    args = parser.parse_args()
    run(args.folder, args.verbose)
