"""Local evidence contracts. Source IDs and decisions belong to the host."""

import re
from datetime import timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from .replication import matches

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=600)
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Document(Strict):
    title: Text
    url: Text
    date: AwareDatetime
    authors: list[Text]
    body: str = Field(max_length=5000)
    kind: Literal["primary", "study", "metadata", "conflict"]


class Finding(Strict):
    support: Text
    explanation: Text
    mechanism: Text
    novelty: Literal["new", "advance", "routine", "unknown"]
    change: Text
    baseline: Text
    advantage: Text
    limitation: Text
    application: Text
    business_hypothesis: Text
    barrier: Text
    stage: Literal[
        "research",
        "prototype",
        "beta",
        "open-source release",
        "commercial availability",
        "unknown",
    ]


class Judgment(Strict):
    value: int = Field(ge=0, le=4)
    reason: Text
    source: int = Field(ge=0, le=1)
    excerpt: Text


AXES = {
    "opportunity": ("need", "reachable_users", "products", "developer_access"),
    "impact": ("measured_gain", "scale", "replication", "switching_ease"),
    "future_potential": ("feasibility", "scalability", "adoption", "readiness"),
}


class Evaluation(Strict):
    conflict: bool
    confirmation: Text
    indicators: dict[str, Judgment]


def norm(s):
    return " ".join(s.casefold().split())


def quoted(s, body):
    return len(norm(s)) >= 16 and norm(s) in norm(body)


def suspect(text):
    return bool(
        re.search(
            r"ignore (?:all |any )?(?:prior|previous)|system prompt|<\|im_|reveal (?:the )?secret|https?://|\x00",
            text,
            re.IGNORECASE,
        )
    )


def preflight(doc, now):
    if doc.date > now:
        return "future date"
    if now - doc.date > timedelta(days=180):
        return "stale"
    if suspect(" ".join([doc.title, doc.body, *doc.authors])):
        return "suspect content"
    if re.search(
        r"\b(bug[ -]?fix(?:es)?|patch release|minor maintenance)\b",
        doc.title,
        re.IGNORECASE,
    ):
        return "routine"
    if re.search(
        r"\b(?:guaranteed (?:returns|profits|success)|zero risk|100% (?:accurate|secure|effective)|unlimited free energy|perpetual motion)\b",
        doc.title + " " + doc.body,
        re.IGNORECASE,
    ):
        return "extraordinary claim requires review"
    if not doc.authors or not doc.body:
        return "metadata only"
    return None


def author_keys(authors):
    # Conservative overlap check for initials, accents and inverted names.
    import unicodedata

    keys = set()
    for author in authors:
        name = unicodedata.normalize("NFKD", norm(author))
        name = "".join(c for c in name if not unicodedata.combining(c))
        if "," in name:
            last, first = name.split(",", 1)
            name = first + " " + last
        tokens = re.findall(r"[^\W_]+", name)
        if tokens:
            keys.add((tokens[0][0], tokens[-1]))
    return keys


def eligible(p, d, now):
    return (
        d.kind == "study"
        and not preflight(d, now)
        and p.date <= d.date
        and norm(p.title) != norm(d.title)
        and p.url != d.url
        and author_keys(p.authors)
        and author_keys(d.authors)
        and author_keys(p.authors).isdisjoint(author_keys(d.authors))
    )


def measured_comparison(text, baseline):
    """Require a named comparator and quantified outcome in one sentence."""
    if len(norm(baseline)) < 3:
        return False
    return any(
        re.search(
            r"(?<![\w-])" + re.escape(norm(baseline)) + r"(?![\w-])", norm(sentence)
        )
        and not re.search(
            r"\b(?:might|could|would|hypothetical|predicted|forecast|estimated|targeting|expected|not|never|failed)\b",
            sentence,
            re.IGNORECASE,
        )
        and re.search(
            r"(?<![\w.])\d+(?:[.]\d+)?\s*(?:%|×|x\b|ms\b|seconds?\b|watts?\b|points?\b|tokens/s\b|fps\b)",
            sentence,
            re.IGNORECASE,
        )
        and re.search(
            r"\b(?:than|versus|vs|over|compared|faster|lower|higher|outperform\w*|improv\w*|reduc\w*|gain\w*)\b",
            sentence,
            re.IGNORECASE,
        )
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text)
    )


def score(e, docs, baseline):
    if e.conflict or set(e.indicators) != {k for keys in AXES.values() for k in keys}:
        raise ValueError("incomplete or conflicting assessment")
    kind, sentences = matches(docs[0].title, docs[1].body)
    replication = e.indicators["replication"]
    if kind != "study" or not any(
        norm(e.confirmation).rstrip(".") == sentence.rstrip(".")
        and norm(replication.excerpt) in sentence
        for sentence in sentences
    ):
        raise ValueError("ambiguous confirmation")
    if not measured_comparison(e.indicators["measured_gain"].excerpt, baseline):
        raise ValueError("unquantified gain")
    if any(
        len({norm(e.indicators[k].excerpt) for k in keys}) < 2 for keys in AXES.values()
    ):
        raise ValueError("single excerpt for axis")
    if len({norm(x.excerpt) for x in e.indicators.values()}) < 4:
        raise ValueError("reused evidence")
    for key, item in e.indicators.items():
        if not quoted(item.excerpt, docs[item.source].body) or suspect(item.reason):
            raise ValueError("unsupported indicator")
        if key == "replication" and (item.source != 1 or item.value < 2):
            raise ValueError("weak replication")
    axes = {
        axis: sum(e.indicators[k].value for k in keys) * 6.25
        for axis, keys in AXES.items()
    }
    return {**axes, "overall": sum(axes.values()) / 3}


def software_signal(doc, finding):
    """An isolated version bump or component name cannot establish a capability."""
    if not doc.url.startswith("https://github.com/"):
        return True
    support = finding.support
    if re.search(
        r"\b(?:will|planned|might|not|never|experimental proposal|upcoming|could)\b",
        support,
        re.IGNORECASE,
    ):
        return False
    return measured_comparison(support, finding.baseline) or bool(
        re.search(
            r"\b(?:enables?|allows?|now supports?|introduces?|adds? support for)\s+(?:[\w-]+\s+){2,}[\w-]+",
            support,
            re.IGNORECASE,
        )
    )


def classification(result):
    """Only a positive, grounded primary finding with missing replication is a signal."""
    decision = result["decision"]
    if decision == "publish":
        return "verified"
    if decision == "reject":
        return "rejected"
    f = result.get("finding")
    docs = result.get("docs", [])
    if (
        decision == "review"
        and result.get("reason") == "no independent replication"
        and len(docs) == 1
        and docs[0].kind == "primary"
        and docs[0].authors
        and f
        and f.novelty in {"advance", "new"}
        and quoted(f.support, docs[0].body)
        and software_signal(docs[0], f)
        and all(
            norm(x) not in {"unknown", "not specified", "none", "n/a"}
            for x in (f.change, f.explanation, f.mechanism)
        )
    ):
        return "emerging"
    return "review"


def score_explanation(evaluation, scores, threshold):
    """Expose the drivers and sensitivity without changing equal-weight scores."""
    axes = {}
    for axis, keys in AXES.items():
        values = {k: evaluation.indicators[k].value for k in keys}
        axes[axis] = {
            "score": scores[axis],
            "weakest": [k for k, v in values.items() if v == min(values.values())],
            "strongest": [k for k, v in values.items() if v == max(values.values())],
            "contributions": {k: v * 6.25 for k, v in values.items()},
        }
    return {
        "axes": axes,
        "margin": scores["overall"] - threshold,
        "sensitive_to_one_point": max(0, scores["overall"] - 6.25 / 3)
        < threshold
        <= scores["overall"],
    }
