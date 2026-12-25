"""Manual local model check using synthetic cases without replication evidence."""

from datetime import UTC, datetime

from backend.intelligence.agent import assess
from backend.intelligence.model import Local
from backend.intelligence.policy import Document, classification

CASES = [
    (
        "CacheTile",
        "advance",
        "CacheTile uses a shared index to avoid repeated reads. In lab tests CacheTile cut memory use by 32% compared with PlainCache. Tests used a single workstation.",
    ),
    (
        "LightRoute",
        "advance",
        "LightRoute introduces a passive optical switch that routes signals by wavelength. A prototype reduced switching time by 24% compared with RelayOne. The prototype requires precise alignment.",
    ),
    (
        "GridView",
        "routine",
        "GridView corrects spelling errors in the help menu. All functions and benchmark results are unchanged from the previous release.",
    ),
    (
        "ArrayKit",
        "routine",
        "ArrayKit refreshes the examples and updates contributor names. The library code is identical to the previous version.",
    ),
    (
        "MapCore",
        "proposal",
        "We plan to investigate whether MapCore could reduce energy use by batching updates. No implementation or experimental results exist yet.",
    ),
    (
        "FlowTest",
        "negative",
        "We tested FlowTest using the same algorithm as BaseFlow. FlowTest did not improve throughput or reduce costs. We found no new capabilities.",
    ),
]


def trial(model_factory=Local):
    now = datetime(2025, 1, 1, tzinfo=UTC)
    results = []
    for i, (name, label, body) in enumerate(CASES):
        doc = Document(
            title=name,
            authors=["Example Team"],
            body=body,
            date=now,
            url=f"https://example.org/trial/{i}",
            kind="primary",
        )
        result = assess(doc, lambda _: [], model_factory(), now)
        verdict = classification(result)
        print(name, label, verdict, result["reason"], flush=True)
        if verdict == "verified" or "scores" in result:
            raise AssertionError("Uncorroborated case received a score")
        results.append((label == "advance", verdict == "emerging"))
    print(
        "True signals",
        results.count((True, True)),
        "missed advances",
        results.count((True, False)),
        "false signals",
        results.count((False, True)),
        "other cases withheld",
        results.count((False, False)),
    )


if __name__ == "__main__":
    trial()
