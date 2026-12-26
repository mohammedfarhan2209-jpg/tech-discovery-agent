import json
import re
from datetime import datetime
from urllib.parse import quote
from xml.etree import ElementTree as ET

from ..discovery.model import paper_id
from ..discovery.network import Deferred
from .policy import Document, author_keys, norm, suspect
from .replication import document_matches, introduced_name, labels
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


def documents(records, identifier=None):
    for entry in records:
        if entry.findtext("{*}title", "").strip().casefold() == "error":
            raise ValueError("paper search error")
        key = entry.findtext("{*}id", "").split("/")[-1]
        if not re.fullmatch(r"\d{4}\.\d{4,5}v\d+", key):
            continue
        if identifier is not None and identifier not in (key, key.partition("v")[0]):
            continue
        yield Document(
            url="https://arxiv.org/abs/" + key,
            title=" ".join(entry.findtext("{*}title", "").split()),
            authors=[x.text for x in entry.findall("{*}author/{*}name") if x.text],
            body=" ".join(entry.findtext("{*}summary", "").split())[:3500],
            date=datetime.fromisoformat(entry.findtext("{*}updated")),
            kind="study",
        )


def crossref_paper(work, key, title, get, cutoff):
    """Find the publisher's work in arXiv without following publisher URLs."""
    words = re.findall(r"[^\W_]+", title, re.UNICODE)
    if len(words) < 3 or suspect(title):
        return None
    # A short literal title phrase locates candidates. It never proves identity.
    phrase = quote('"' + " ".join(words[:7]) + '"', safe="")
    records = entries(
        get("papers", "/api/query?search_query=ti:" + phrase + "&max_results=5")
    )
    if len(records) > 5:
        raise ValueError("oversized title search")
    authors = author_keys(
        [
            f"{a['given']} {a['family']}"
            for a in work.get("author", [])
            if isinstance(a, dict) and a.get("given") and a.get("family")
        ]
    )
    matches = []
    for record in records:
        doi = record.findtext("{http://arxiv.org/schemas/atom}doi", "").strip().lower()
        if doi != key or not re.fullmatch(
            r"https?://arxiv\.org/abs/[0-9]{4}\.[0-9]{4,5}v[1-9][0-9]*",
            record.findtext("{*}id", ""),
        ):
            continue
        for doc in documents([record]):
            if (
                norm(doc.title) != norm(title)
                or not doc.body
                or not doc.authors
                or (cutoff is not None and doc.date > cutoff)
                or (authors and not authors.intersection(author_keys(doc.authors)))
            ):
                continue
            matches.append(doc.model_copy(update={"kind": "primary"}))
    return matches[0] if len(matches) == 1 else None


def primary(row, get, *, cutoff=None):
    source, key, title, url, event = row
    if source in ("arxiv", "hn"):
        identifier = paper_id(url)
        if not identifier:
            return None
        records = entries(get("papers", "/api/query?id_list=" + identifier))
        matches = list(documents(records, identifier))
        if len(matches) != 1 or (
            source == "arxiv" and norm(title) != norm(matches[0].title)
        ):
            if source == "arxiv":
                # A partial feed must never overwrite a prior assessment.
                raise Deferred
            return None
        return matches[0].model_copy(update={"kind": "primary"})
    if source == "github":
        return software(row, get)
    if source == "crossref" and re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", key):
        work = json.loads(get("crossref", "/works/" + quote(key, safe="")))["message"]
        if (
            url == "https://doi.org/" + key
            and work["DOI"].lower() == key
            and norm(work["title"][0]) == norm(title)
            and work["published"]["date-parts"][0]
            == [event.year, event.month, event.day]
        ):
            if cutoff is None or event <= cutoff:
                match = crossref_paper(work, key, title, get, cutoff)
                if match:
                    return match
            return Document(
                url=url, title=title, authors=[], body="", date=event, kind="metadata"
            )
    return None


def followup(doc, get, audit=None, *, cutoff=None):
    names = labels(doc.title)
    alias = introduced_name(doc)
    if alias:
        names = [alias, *names][:3]
        if audit is not None:
            audit["introduced_name"] = alias
    original = paper_id(doc.url)
    terms = ["all:" + quote(f'"{name}"') for name in names]
    if original:
        base = original.partition("v")[0]
        terms.append(f"abs:%22{base}%22")
    if not terms:
        return []
    query = "+OR+".join(terms)
    actions = "+OR+".join(
        "abs:" + word for word in ("replicate", "replicated", "reproduce", "reproduced")
    )
    focused = f"%28{query}%29+AND+%28{actions}%29"
    results = []
    seen = set()
    older = 0
    for search in (query, focused):
        path = "/api/query?search_query=" + search + "&max_results=8"
        page = entries(get("papers", path))
        if len(page) > 8:
            raise ValueError("paper search exceeded result limit")
        eligible_entries = len(page)
        for study in documents(page):
            # Future papers must not contribute to the audit or suppress an
            # eligible record with the same ID, even if nobody scores them.
            if cutoff is not None and study.date > cutoff:
                eligible_entries -= 1
                continue
            identifier = paper_id(study.url)
            if not identifier or identifier in seen:
                continue
            if original and original.partition("v")[0] == identifier.partition("v")[0]:
                continue
            seen.add(identifier)
            if study.date < doc.date:
                older += 1
                # An earlier namesake cannot be a response to a newly
                # introduced alias. Keep other conflict checks conservative.
                if alias:
                    continue
            kind, _ = document_matches(doc, study.body)
            if kind != "unconfirmed":
                results.append(study.model_copy(update={"kind": kind}))
        if audit is not None:
            audit["searches"] = audit.get("searches", 0) + 1
            audit["unique_versions_screened"] = len(seen)
            audit["named_claims"] = len(results)
            if older:
                audit["predating_primary"] = older
        # Only refine a saturated first search. A failed second request must
        # propagate so a partial result cannot replace a previous assessment.
        if eligible_entries < 8:
            break
    return results
