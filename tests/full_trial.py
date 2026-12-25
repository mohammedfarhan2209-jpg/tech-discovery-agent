"""Local model trial with two synthetic documents and preassigned citations."""

from datetime import UTC, datetime, timedelta
from xml.etree import ElementTree as ET

from backend.intelligence.agent import assess
from backend.intelligence.model import Local
from backend.intelligence.policy import Document, Evaluation
from backend.intelligence.research import followup
from backend.intelligence.runner import checked_report

NOW = datetime(2025, 4, 1, tzinfo=UTC)
EVIDENCE = {
    "need": "Warehouse teams reported that delayed inventory updates caused 320 missed shipments last month.",
    "reachable_users": "Our distribution partner serves 800 warehouse operators through its existing platform.",
    "products": "Inventory tracking and order routing products now integrate ParcelFlow.",
    "developer_access": "Developers can download a public SDK and API documentation.",
    "measured_gain": "ParcelFlow reduced latency by 32% compared with QueueBase.",
    "scale": "The field trial processed 20 million orders at 60 warehouses.",
    "switching_ease": "All 60 sites migrated from QueueBase in one day without code changes.",
    "feasibility": "A working prototype ran continuously for 90 days on standard hardware.",
    "scalability": "Throughput increased eightfold when we scaled from one to eight servers.",
    "adoption": "Forty warehouse operators have paid for annual subscriptions.",
    "readiness": "The commercial release includes round-the-clock support and an uptime guarantee.",
}
PRIMARY = Document(
    kind="primary",
    url="https://arxiv.org/abs/0000.00001v1",
    title="ParcelFlow: accelerated inventory updates",
    authors=["Avery Martin"],
    date=NOW - timedelta(days=14),
    body="ParcelFlow introduces an adaptive queue that combines repeated inventory updates before writing them to disk. The design requires extra memory during demand spikes. "
    + " ".join(EVIDENCE.values()),
)
CONFIRMATION = (
    "We independently reproduced ParcelFlow results at twelve additional warehouses."
)
STUDY = Document(
    kind="study",
    url="https://arxiv.org/abs/0000.00002v1",
    title="Independent warehouse evaluation",
    authors=["Jamie Robinson"],
    date=NOW,
    body=CONFIRMATION + " ParcelFlow reduced latency by 31% compared with QueueBase.",
)


def search(doc):
    entry = ET.Element("entry")
    for tag, text in [
        ("id", STUDY.url),
        ("title", STUDY.title),
        ("summary", STUDY.body),
        ("updated", STUDY.date.isoformat()),
    ]:
        ET.SubElement(entry, tag).text = text
    ET.SubElement(ET.SubElement(entry, "author"), "name").text = STUDY.authors[0]
    return followup(doc, lambda *_: b"<feed>" + ET.tostring(entry) + b"</feed>")


def citation_audit(evaluation):
    expected = {key: {(0, excerpt)} for key, excerpt in EVIDENCE.items()}
    expected["replication"] = {(1, CONFIRMATION)}
    expected["measured_gain"].add((1, STUDY.body.removeprefix(CONFIRMATION).strip()))
    missing = sorted(expected.keys() - evaluation.indicators.keys())
    misplaced = sorted(
        key
        for key, item in evaluation.indicators.items()
        if (item.source, item.excerpt) not in expected.get(key, set())
    )
    return {"missing": missing, "misplaced": misplaced}


def run():
    model = Local()
    audit = None

    def infer(schema, docs, cutoff):
        nonlocal audit
        value = model(schema, docs, cutoff)
        if schema is Evaluation:
            audit = citation_audit(value)
        return value

    result = assess(PRIMARY, search, infer, NOW)
    print("Agent steps", result["trace"])
    print("Decision", result["decision"], result["reason"])
    print("Citation audit", audit)
    if audit is None:
        raise AssertionError("Evaluation step was not reached")
    if "scores" in result:
        saved = checked_report(result, 75, NOW)
        print("Synthetic scores", saved["scores"])
        print("Offline replay passed", saved["score_replayed"])
        if any(audit.values()):
            raise AssertionError("Agent scored a case with misplaced evidence")


if __name__ == "__main__":
    run()
