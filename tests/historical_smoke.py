"""Manual, offline model trial using locally saved arXiv version-one records."""

import sys
from datetime import date
from pathlib import Path

from backend.intelligence.agent import assess
from backend.intelligence.model import Local
from backend.intelligence.policy import Document, classification

CASES = {
    "1810.04805v1": (
        "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
        date(2018, 10, 11),
    ),
    "1512.03385v1": (
        "Deep Residual Learning for Image Recognition",
        date(2015, 12, 10),
    ),
    "1706.03762v1": ("Attention Is All You Need", date(2017, 6, 12)),
    "2005.14165v1": ("Language Models are Few-Shot Learners", date(2020, 5, 28)),
}


def run(folder):
    for key, (title, day) in CASES.items():
        doc = Document.model_validate_json((folder / f"{key}.json").read_text())
        if (
            doc.date.date() != day
            or doc.title != title
            or doc.url != "https://arxiv.org/abs/" + key
        ):
            raise ValueError("Expected original version and date")
        result = assess(
            doc.model_copy(update={"kind": "primary"}), lambda _: [], Local(), doc.date
        )
        print(
            key,
            result["decision"],
            classification(result),
            result["reason"],
            result["finding"].novelty
            if "finding" in result
            else "no supported finding",
            flush=True,
        )
        if result["decision"] != "review":
            raise AssertionError(
                "Expected supported extraction with no independent study"
            )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
