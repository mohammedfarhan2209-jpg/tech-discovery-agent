"""Replay a small, hand-labelled arXiv sample against the sentence matcher."""

import argparse
from hashlib import sha256
from pathlib import Path

from backend.intelligence.policy import Document
from backend.intelligence.replication import matches

# Labels denote a direct result claim in a single sentence, not verification.
# Names are supplied manually to isolate matching from retrieval and title parsing.
CASES = {
    "2201.01703v1": (
        "TryOnGAN",
        "unconfirmed",
        "cc15236f97c805ecb5f2ec77bb08ba2a35cd2bcebfd14ecf878e2b830863d1de",
    ),
    "2611.01230v1": (
        "INP-Former",
        "study",
        "45846e8ab60c416386b42e025259e4ccd30ec6ce4fbe0d76d982f4592c2e7b1f",
    ),
    "1912.03606v1": (
        "CheXNet",
        "study",
        "531464736f42df43752c5b84518b24b91c67c524687bbafbfade6a862b8cde80",
    ),
    "2604.23396v1": (
        "PAG",
        "unconfirmed",
        "c319f47eaaf9c4ecbc5f8b6c3d0b7d28ebf46aff17614f5b4a0dd941e16e16cf",
    ),
}


ADDITIONAL = {
    "2409.18807v1": (
        "Chameleon",
        "study",
        "010046f15a4e43b5c9036e9563ae425e4d99a584424779d777c7bac519e87bf2",
    ),
    "2507.09483v1": (
        "UMBRELA",
        "unconfirmed",
        "8363b9400d9a5413ac1dff55f5ae21743ae1a927f922ef0ddf8f50130f1d303a",
    ),
    "2312.16183v1": (
        "LightGCN",
        "study",
        "f84db4e612959f458c8f99b9c4a04f8e477ce23072f27b51ecfcabd1718bebe2",
    ),
    "1910.13058v1": (
        "CriticalReview",
        "conflict",
        "8ae6bb157a9a8a20dd7033b97cee00ad9a83bfdbfa288f2c143c034272ebd10f",
    ),
}


def check_record(key, doc):
    name, expected, fingerprint = (CASES | ADDITIONAL)[key]
    if (
        doc.url != "https://arxiv.org/abs/" + key
        or sha256(doc.body.encode()).hexdigest() != fingerprint
    ):
        raise ValueError(f"Unexpected version or abstract for {key}")
    actual, _ = matches(name, doc.body)
    print(key, name, expected, actual)
    return actual == expected


def run(records):
    if set(records) != set(CASES):
        raise ValueError("Expected all four pinned arXiv records")
    results = [check_record(key, records[key]) for key in CASES]
    print("Matching labels", sum(results), "of", len(results))
    if not all(results):
        raise AssertionError("Unexpected replication match")


def live_records(cases=CASES):
    import httpx

    from backend.db import connect
    from backend.discovery.network import Deferred
    from backend.intelligence.research import papers
    from backend.intelligence.runner import Tools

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
        try:
            body = Tools(db, client)("papers", "/api/query?id_list=" + ",".join(cases))
        except Deferred as exc:
            raise SystemExit(
                "arXiv unavailable or on cooldown. Retry later or use --folder."
            ) from exc
        return {d.url.rsplit("/", 1)[1]: d for d in papers(body)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--live", action="store_true")
    group.add_argument("--folder", type=Path)
    parser.add_argument(
        "--additional",
        action="store_true",
        help="Report the second sample, including known misses",
    )
    args = parser.parse_args()
    cases = ADDITIONAL if args.additional else CASES
    prefix = "fresh" if args.additional else "pair"
    records = (
        live_records(cases)
        if args.live
        else {
            key: Document.model_validate_json(
                (args.folder / f"{prefix}-{key}.json").read_text()
            )
            for key in cases
        }
    )
    if args.additional:
        if set(records) != set(cases):
            raise ValueError("Incomplete second sample")
        results = [check_record(key, records[key]) for key in cases]
        print("Matching labels", sum(results), "of", len(results))
    else:
        run(records)
