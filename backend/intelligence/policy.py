"""Local evidence contracts. Source IDs and decisions belong to the host."""

import re
from datetime import timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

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
    if not doc.authors or not doc.body:
        return "metadata only"
    return None


def eligible(p, d, now):
    return (
        d.kind == "study"
        and not preflight(d, now)
        and p.date <= d.date
        and norm(p.title) != norm(d.title)
        and p.url != d.url
        and set(map(norm, p.authors)).isdisjoint(map(norm, d.authors))
    )


def score(e, docs):
    if e.conflict or set(e.indicators) != {k for keys in AXES.values() for k in keys}:
        raise ValueError("incomplete or conflicting assessment")
    if (
        not quoted(e.confirmation, docs[1].body)
        or not re.search(r"\b(replicate|reproduce)d?\b", e.confirmation, re.IGNORECASE)
        or re.search(
            r"\b(no|not|never|failed|cannot|unable)\b", e.confirmation, re.IGNORECASE
        )
    ):
        raise ValueError("ambiguous confirmation")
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
