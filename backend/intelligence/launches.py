"""Early market estimates. These never enter the verified evidence score."""

import json
import re
from datetime import UTC, datetime, timedelta
from html import unescape
from typing import Literal

from pydantic import AwareDatetime, Field, ValidationError

from ..discovery.sources import announcement
from .model import LaunchAssessment
from .policy import Document, Strict, Text, norm, suspect
from .queue import LATEST
from .software import notes, public_project

WINDOW = timedelta(days=30)
POINTS = {"limited": 25, "moderate": 50, "strong": 75, "exceptional": 100}
DIMENSIONS = ("opportunity", "impact", "future_potential")
UPDATE = re.compile(
    r"\b(?:waitlist|coming soon|pre[- ]?order|sign up for early access|"
    r"roundup|fundraising|newsletter|tutorial|changelog|bug fixes|rebrand|"
    r"version [2-9]|(?:v|version )?[2-9]\d*\.\d+)\b|^awesome[- ]",
    re.IGNORECASE,
)


class Release(Strict):
    kind: Literal["Show HN", "Launch HN", "GitHub release"]
    date: AwareDatetime
    url: str
    heading: Text
    description: Text
    detail: str = Field(default="", max_length=850)
    attention: int | None = Field(ge=0)


def lookup(row, get, now):
    source, key, title, url, event = row
    if not now - WINDOW <= event <= now or suspect(title):
        return None
    if source == "hn" and re.fullmatch(r"[1-9][0-9]{0,17}", key):
        item = json.loads(get("hn", f"/v0/item/{key}.json"))
        match = announcement(item, int(key), now)
        if not match or (match.title, match.url, match.when) != (title, url, event):
            return None
        kind = "Show HN" if title.lower().startswith("show hn:") else "Launch HN"
        heading = title.split(":", 1)[1].strip()
        body = unescape(re.sub(r"<[^>]*>", " ", item.get("text") or ""))
        body = " ".join(re.sub(r"https?://\S+", "", body).split())[:1000]
        return Release(
            kind=kind,
            date=event,
            heading=heading,
            description=body or heading,
            url=f"https://news.ycombinator.com/item?id={key}",
            attention=item.get("score"),
        )
    if source != "github":
        return None
    repo = public_project(row, get)
    if (
        not repo
        or not repo.get("description")
        or not 5 <= repo.get("stargazers_count", 0) <= 1000
    ):
        return None
    # Reject release series. A recent repository alone is never a launch.
    releases = json.loads(get("github", f"/repos/{title}/releases?per_page=2"))
    if not isinstance(releases, list) or len(releases) != 1:
        return None
    rel = releases[0]
    tag = rel["tag_name"]
    if (
        rel["draft"] is not False
        or rel["prerelease"] is not False
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,78}", tag)
        or UPDATE.search(tag)
        or re.search(r"(?:^|[-.])(?:rc|beta|alpha|preview)\d*", tag, re.IGNORECASE)
        or rel["html_url"] != url + "/releases/tag/" + tag
    ):
        return None
    published = datetime.fromisoformat(rel["published_at"])
    if not event <= published <= now:
        return None
    description = " ".join(repo["description"].split())
    detail = " ".join(notes(rel.get("body") or ""))[:850]
    return Release(
        kind="GitHub release",
        date=published,
        heading=title.split("/")[1],
        description=description[:500],
        url=rel["html_url"],
        attention=repo.get("stargazers_count"),
        detail=detail,
    )


def valid_name(name, heading):
    return bool(
        1 < len(name) <= 64
        and len(name.split()) <= 6
        and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", heading, re.IGNORECASE)
        and any(c.isalpha() for c in name)
        and norm(name)
        not in {
            "unknown",
            "show hn",
            "launch hn",
            "none",
            "unnamed",
            "n/a",
            "i built",
            "i made",
        }
        and not re.match(
            r"^(?:a |an |i |we |my |the first |open source )", name, re.IGNORECASE
        )
    )


def mentions_source(info, source):
    """Require a content word beyond the product name. This is not fact checking."""
    generic = {
        "that",
        "this",
        "from",
        "with",
        "tool",
        "your",
        "using",
        "into",
        "which",
        "have",
        "user",
        "users",
    }

    def words(text):
        return set(re.findall(r"\w{4,}", norm(text)))

    original = words(f"{source.heading} {source.description} {source.detail}")
    return bool((words(info.explanation) & original) - generic - words(info.name))


class Launch(Strict):
    source: Release
    analysis: LaunchAssessment

    def public(self):
        info = self.analysis
        if (
            not info.is_product
            or not valid_name(info.name, self.source.heading)
            or len(info.explanation) < 12
            or suspect(info.model_dump_json())
            or not mentions_source(info, self.source)
        ):
            raise ValueError("Unidentified product")
        ratings = {}
        for key in DIMENSIONS:
            estimate = getattr(info, key)
            points = (
                POINTS.get(estimate.level)
                if not re.search(
                    r"\b(?:unknown|insufficient (?:information|evidence)|lack of (?:information|data)|no (?:information|evidence|data) (?:on|about|available))\b",
                    norm(estimate.reason),
                )
                else None
            )
            ratings[key] = {"value": points, "reason": estimate.reason}
        values = [r["value"] for r in ratings.values()]
        overall = round(sum(values) / 3) if None not in values else None
        return {
            "source": self.source.model_dump(mode="json"),
            "name": info.name,
            "explanation": info.explanation,
            "uncertainty": info.uncertainty,
            "ratings": ratings,
            "overall": overall,
        }


def assess_launch(row, get, model, now):
    result = {
        "decision": "review",
        "reason": "No qualifying recent launch found",
        "launch_checked": True,
    }
    source = lookup(row, get, now)
    if not source:
        return result
    body = f"{source.description} {source.detail}".strip()
    if (
        suspect(body)
        or UPDATE.search(source.heading + " " + source.description)
        or len(body) < 12
    ):
        return {**result, "reason": "Insufficient or ineligible launch evidence"}
    unit = "GitHub stars" if source.kind == "GitHub release" else "Hacker News points"
    evidence = Document(
        title=source.heading,
        body=body
        + (f" ({source.attention} {unit})" if source.attention is not None else ""),
        url=source.url,
        authors=[],
        date=source.date,
        kind="metadata",
    )
    analysis = model(LaunchAssessment, [evidence], now)
    if source.kind == "GitHub release":
        analysis = analysis.model_copy(update={"name": source.heading})
    launch = Launch(source=source, analysis=analysis)
    try:
        launch.public()
    except ValueError:
        return {**result, "reason": "No clearly named, available technology identified"}
    return {
        **result,
        "reason": "Early launch estimate, adoption unconfirmed",
        "launch": launch.model_dump(mode="json"),
    }


# Keep raw research and early market estimates separate. No schema change.
RECENT = (
    LATEST
    + """
, recent AS (
    SELECT DISTINCT ON (o.candidate_id)
      o.candidate_id AS id,o.source,o.external_id,o.title,o.url,o.event_time,
      l.report,l.evaluated_at,st.resume_at,
      coalesce(l.report->>'launch_checked'='true',false) AS checked
    FROM observations o
    JOIN source_state st ON st.name=o.source
    LEFT JOIN latest l ON o.candidate_id=l.candidate_id
    WHERE o.event_time BETWEEN now()-interval '30 days' AND now()
      AND (l.id IS NULL OR (l.decision='review'
        AND coalesce(l.report->>'classification','review')='review'))
      AND ((o.source='hn' AND o.title ~* '^(show|launch) hn: ')
        OR (o.source='github' AND o.external_id ~ '^[0-9]+$'))
    ORDER BY o.candidate_id, (o.source='hn') DESC, o.event_time DESC, o.external_id DESC
) """
)


def pending_launches(db, limit, fresh_only=False):
    return db.execute(
        RECENT
        + """
    , ranked AS (
      SELECT recent.*, row_number() OVER (PARTITION BY source ORDER BY
        checked, event_time DESC, id DESC) AS position
      FROM recent
      WHERE (resume_at IS NULL OR resume_at<=now())
      AND (NOT checked OR (NOT %s AND source='github' AND report->'launch' IS NULL
                           AND evaluated_at<=now()-interval '24 hours'))
    )
    SELECT id,source,external_id,title,url,event_time,report
    FROM ranked WHERE source!='github' OR position<=3
    ORDER BY checked, position, (source='hn') DESC LIMIT %s""",
        (fresh_only, limit),
    ).fetchall()


def launch_feed(db):
    total, waiting = db.execute(
        RECENT
        + """
        SELECT count(*),count(*) FILTER (WHERE NOT checked) FROM recent"""
    ).fetchone()
    rows = db.execute(
        LATEST
        + """
        SELECT candidate_id,report->'launch',evaluated_at
        FROM latest WHERE decision='review' AND report ? 'launch'
        AND evaluated_at>=now()-interval '30 days'
        ORDER BY evaluated_at DESC,candidate_id DESC"""
    ).fetchall()
    now = datetime.now(UTC)
    items = []
    seen = set()
    for cid, raw, checked in rows:
        try:
            entry = Launch.model_validate_json(json.dumps(raw))
            if not now - WINDOW <= entry.source.date <= now:
                continue
            item = entry.public()
        except (ValidationError, ValueError, TypeError):
            continue
        key = norm(item["name"])
        if key in seen:
            continue
        seen.add(key)
        items.append({"id": cid, "evaluated_at": checked, **item})
    return {
        "total": total,
        "waiting": waiting,
        "items": items,
        "as_of": now.isoformat(),
    }
