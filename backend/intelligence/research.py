import json
import re
from datetime import datetime
from urllib.parse import quote
from xml.etree import ElementTree as ET

from .policy import Document, norm
from .replication import labels, matches


def papers(body):
    raw = body.decode("utf8")
    if "<!" in raw or "\x00" in raw:
        raise ValueError("unsafe xml")
    for entry in ET.fromstring(raw).findall("{*}entry"):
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
    if source in ("arxiv", "hn") and re.fullmatch(
        r"https://arxiv.org/abs/\d{4}\.\d{4,5}(v\d+)?", url
    ):
        for doc in papers(get("papers", "/api/query?id_list=" + url.split("/")[-1])):
            if doc.url == url or re.sub(r"v\d+$", "", doc.url) == url:
                if source == "arxiv" and norm(title) != norm(doc.title):
                    return None
                return doc.model_copy(update={"kind": "primary"})
    if source == "github" and re.fullmatch(r"release-\d+", key):
        item = json.loads(get("github", "/repos/ollama/ollama/releases/" + key[8:]))
        if (
            item["html_url"] == url
            and datetime.fromisoformat(item["published_at"]) == event
            and not item["draft"]
        ):
            return Document(
                url=url,
                title=title,
                authors=["Ollama"],
                date=event,
                body=re.sub(r"https?://\S+", "[link]", item["body"])[:3000],
                kind="primary",
            )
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


def followup(doc, get):
    names = labels(doc.title)
    if not names:
        return []
    query = "+OR+".join("all:" + quote('"' + name + '"') for name in names)
    path = "/api/query?search_query=" + query + "&max_results=8"
    results = []
    for study in papers(get("papers", path)):
        if re.sub(r"v\d+$", "", doc.url) == re.sub(r"v\d+$", "", study.url):
            continue
        kind, _ = matches(doc.title, study.body)
        if kind != "unconfirmed":
            results.append(study.model_copy(update={"kind": kind}))
    return results
