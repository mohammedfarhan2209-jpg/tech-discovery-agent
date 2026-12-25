import json
import re
from datetime import datetime
from urllib.parse import quote
from xml.etree import ElementTree as ET

from ..discovery.model import paper_id
from .policy import Document, norm
from .replication import labels, matches
from .software import software


def entries(body):
    raw = body.decode("utf8")
    if "<!" in raw or "\x00" in raw:
        raise ValueError("unsafe xml")
    feed = ET.fromstring(raw)
    if feed.tag.split("}")[-1] != "feed":
        raise ValueError("unexpected paper response")
    return feed.findall("{*}entry")


def papers(body):
    yield from documents(entries(body))


def documents(records):
    for entry in records:
        if entry.findtext("{*}title", "").strip().casefold() == "error":
            raise ValueError("paper search error")
        key = entry.findtext("{*}id", "").split("/")[-1]
        if not re.fullmatch(r"\d{4}\.\d{4,5}v\d+", key):
            continue
        yield Document(
            url="https://arxiv.org/abs/" + key,
            title=" ".join(entry.findtext("{*}title", "").split()),
            authors=[x.text for x in entry.findall("{*}author/{*}name") if x.text],
            body=" ".join(entry.findtext("{*}summary", "").split())[:3500],
            date=datetime.fromisoformat(entry.findtext("{*}updated")),
            kind="study",
        )


def primary(row, get):
    source, key, title, url, event = row
    if source in ("arxiv", "hn"):
        identifier = paper_id(url)
        if not identifier:
            return None
        for doc in papers(get("papers", "/api/query?id_list=" + identifier)):
            returned = doc.url.rsplit("/", 1)[1]
            if identifier in (returned, returned.partition("v")[0]):
                if source == "arxiv" and norm(title) != norm(doc.title):
                    return None
                return doc.model_copy(update={"kind": "primary"})
    if source == "github":
        return software(row, get)
    if source == "crossref" and re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", key):
        work = json.loads(get("crossref", "/works/" + quote(key, safe="")))["message"]
        if (
            work["DOI"].lower() == key
            and norm(work["title"][0]) == norm(title)
            and work["published"]["date-parts"][0]
            == [event.year, event.month, event.day]
        ):
            return Document(
                url=url, title=title, authors=[], body="", date=event, kind="metadata"
            )
    return None


def followup(doc, get, audit=None):
    names = labels(doc.title)
    if not names:
        return []
    query = "+OR+".join("all:" + quote('"' + name + '"') for name in names)
    actions = "+OR+".join(
        "abs:" + word for word in ("replicate", "replicated", "reproduce", "reproduced")
    )
    focused = f"%28{query}%29+AND+%28{actions}%29"
    results = []
    seen = set()
    original = paper_id(doc.url)
    for search in (query, focused):
        path = "/api/query?search_query=" + search + "&max_results=8"
        page = entries(get("papers", path))
        if len(page) > 8:
            raise ValueError("paper search exceeded result limit")
        for study in documents(page):
            identifier = paper_id(study.url)
            if not identifier or identifier in seen:
                continue
            if original and original.partition("v")[0] == identifier.partition("v")[0]:
                continue
            seen.add(identifier)
            kind, _ = matches(doc.title, study.body)
            if kind != "unconfirmed":
                results.append(study.model_copy(update={"kind": kind}))
        if audit is not None:
            audit["searches"] = audit.get("searches", 0) + 1
            audit["unique_versions_screened"] = len(seen)
            audit["named_claims"] = len(results)
        # Only refine a saturated first search. A failed second request must
        # propagate so a partial result cannot replace a previous assessment.
        if len(page) < 8:
            break
    return results
