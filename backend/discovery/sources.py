import json
import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

from .model import lead

FEEDS = {
    "cs.AI": "AI",
    "cs.CR": "Cybersecurity",
    "cs.RO": "Robotics",
    "quant-ph": "Quantum",
    "cs.AR": "Hardware",
    "q-bio": "Biotechnology",
    "cs.DC": "Cloud",
    "astro-ph": "Space",
    "cs.SE": "Software",
}
ROOTS = {
    "papers": "https://export.arxiv.org",
    "arxiv": "https://rss.arxiv.org",
    "github": "https://api.github.com",
    "hn": "https://hacker-news.firebaseio.com",
    "crossref": "https://api.crossref.org",
}
RECENT_AI = "/api/query?search_query=cat:cs.AI&sortBy=submittedDate&sortOrder=descending&max_results=10"
INVALID = (
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    OverflowError,
    OSError,
)


def recent_papers(data, now):
    """Collect metadata only from up to ten recent, versioned submissions."""
    xml = data.decode("utf-8")
    if "<!" in xml or "\0" in xml:
        raise ValueError("unsafe XML")
    feed = ElementTree.fromstring(xml)
    records = feed.findall("{*}entry")
    if feed.tag.split("}")[-1] != "feed" or len(records) > 10:
        raise ValueError("invalid recent papers feed")
    for entry in records:
        if entry.findtext("{*}title", "").strip().lower() == "error":
            raise ValueError("paper API error")
        match = re.fullmatch(
            r"https?://arxiv\.org/abs/(\d{4}\.\d{4,5}v[1-9]\d*)",
            entry.findtext("{*}id", ""),
        )
        if not match:
            continue
        try:
            date = datetime.fromisoformat(entry.findtext("{*}updated", ""))
            if not now - timedelta(days=7) <= date <= now:
                continue
            url = "https://arxiv.org/abs/" + match[1]
            yield lead(url, entry.findtext("{*}title"), url, date, "AI")
        except INVALID:
            continue


def arxiv(get, state):
    found = False
    feeds = list(FEEDS)
    idx = state.get("rotation", 0)
    for i in (0, 1 + idx % (len(feeds) - 1)):
        topic = feeds[i]
        data = get("/rss/" + topic)
        if data is None:
            continue
        xml = data.decode("utf-8")
        if "<!" in xml.replace("<![CDATA[", "") or "\0" in xml:
            raise ValueError("unsafe XML")
        channel = ElementTree.fromstring(xml).find("channel")
        for item in channel.findall("item"):
            kind = item.findtext("{*}announce_type")
            if kind not in ("new", "cross", "replace", "replace-cross", None):
                continue
            url = item.findtext("link")
            if not re.fullmatch(
                r"https://arxiv.org/abs/\d{4}\.\d{4,5}(v\d+)?", url or ""
            ):
                continue
            if kind in ("replace", "replace-cross") and not re.search(
                r"v[1-9][0-9]*$", url
            ):
                continue
            found = True
            yield lead(
                url,
                item.findtext("title"),
                url,
                parsedate_to_datetime(item.findtext("pubDate")),
                FEEDS[topic],
            )
    now = datetime.now(UTC)
    # Empty or unchanged RSS is common on weekends. Share arXiv's budget.
    if not found and now.timestamp() >= state.get("recent_after", 0):
        data = get(RECENT_AI)
        if data is not None:
            yield from recent_papers(data, now)
        state["recent_after"] = int(now.timestamp()) + 86400
    state["rotation"] = idx + 1


def github(get, state):
    # Anonymous public metadata only. Exclude the owner's namespace.
    start = (datetime.now(UTC) - timedelta(days=90)).date()
    search = f"/search/repositories?q=topic:machine-learning+created:>={start}+stars:>100+-user:mohammedfarhan2209-jpg&sort=updated&per_page=15"
    data = get(search)
    if data is not None:
        for repo in json.loads(data)["items"]:
            name = repo["full_name"]
            if (
                repo.get("fork")
                or repo.get("archived")
                or name.lower().startswith("mohammedfarhan2209-jpg/")
            ):
                continue
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", name):
                continue
            yield lead(
                str(repo["id"]),
                name,
                "https://github.com/" + name,
                datetime.fromisoformat(repo["created_at"]),
                "Software",
            )
    data = get("/repos/ollama/ollama/releases?per_page=10")
    if data is not None:
        for rel in json.loads(data):
            if rel["draft"] or rel["prerelease"]:
                continue
            yield lead(
                "release-" + str(rel["id"]),
                "Ollama " + rel["tag_name"],
                rel["html_url"],
                datetime.fromisoformat(rel["published_at"]),
                "AI",
            )


def hn(get, state):
    ids = json.loads(get("/v0/newstories.json", cache=False))
    if not isinstance(ids, list):
        raise TypeError
    seen = state.get("seen", [])
    for key in ids[:8]:
        if type(key) != int or key in seen:
            continue
        item = json.loads(get(f"/v0/item/{key}.json", cache=False))
        if (
            not item
            or item.get("deleted")
            or item.get("dead")
            or item.get("type") != "story"
            or not item.get("url")
        ):
            continue
        try:
            yield lead(
                str(key),
                item["title"],
                item["url"],
                datetime.fromtimestamp(item["time"], UTC),
            )
        except INVALID:
            continue
    state["seen"] = ids[:8]


def crossref(get, state):
    topics = [
        "semiconductor",
        "energy storage",
        "automotive",
        "quantum computing",
        "robotics",
        "biotechnology",
    ]
    idx = state.get("rotation", 0)
    term = topics[idx % len(topics)].replace(" ", "+")
    path = f"/works?query.title={term}&filter=until-pub-date:{datetime.now(UTC).date()}&sort=published&order=desc&rows=50&select=DOI,title,published"
    data = get(path)
    if data is not None:
        for work in json.loads(data)["message"]["items"]:
            try:
                doi = work["DOI"].lower()
                parts = work["published"]["date-parts"][0]
                if len(parts) != 3 or not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", doi):
                    continue
                yield lead(
                    doi,
                    work["title"][0],
                    "https://doi.org/" + doi,
                    datetime(*parts, tzinfo=UTC),
                )
            except INVALID:
                continue
    state["rotation"] = idx + 1


COLLECTORS = {"arxiv": arxiv, "github": github, "hn": hn, "crossref": crossref}


def publication_matches(get, candidate):
    """Check bibliographic consistency only, never technical claims."""
    from urllib.parse import quote

    doi = candidate.key.lower()
    if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", doi):
        raise ValueError("invalid DOI")
    work = json.loads(get("/works/" + quote(doi, safe=""), cache=False))["message"]
    return (
        work["DOI"].lower() == doi
        and " ".join(work["title"][0].split()).casefold() == candidate.title.casefold()
        and work["published"]["date-parts"][0]
        == [candidate.when.year, candidate.when.month, candidate.when.day]
    )


def announcements(get, state):
    """Sample product announcements rather than treating general news as launches."""
    seen = set(state.get("announcements", []))
    ids = []
    for feed, size in (("showstories", 16), ("newstories", 6)):
        data = json.loads(get(f"/v0/{feed}.json", cache=False))
        if not isinstance(data, list):
            raise TypeError("invalid story list")
        ids.extend(
            sorted((i for i in data if type(i) is int and i > 0), reverse=True)[:size]
        )
    for key in dict.fromkeys(ids):
        if key in seen:
            continue
        item = json.loads(get(f"/v0/item/{key}.json", cache=False))
        try:
            row = announcement(item, key, datetime.now(UTC))
            if row:
                yield row
        except INVALID:
            continue
    state["announcements"] = list(dict.fromkeys(ids))


def announcement(item, key, now):
    if (
        not item
        or item.get("id") != key
        or item.get("type") != "story"
        or item.get("dead")
        or item.get("deleted")
        or not re.match(r"^(Show|Launch) HN:\s+", item.get("title", ""), re.IGNORECASE)
    ):
        return None
    date = datetime.fromtimestamp(item["time"], UTC)
    if not now - timedelta(days=30) <= date <= now:
        return None
    discussion = f"https://news.ycombinator.com/item?id={key}"
    return lead(
        str(key), item["title"], item.get("url") or discussion, date, "Software"
    )


def new_projects(get, state):
    """A project is a lead only. The agent must check its releases separately."""
    now = datetime.now(UTC)
    start = (now - timedelta(days=30)).date()
    path = (
        f"/search/repositories?q=created:>={start}+stars:5..1000+fork:false"
        "+archived:false+-user:mohammedfarhan2209-jpg&sort=updated&per_page=15"
    )
    data = get(path)
    if data is None:
        return
    for repo in json.loads(data)["items"][:15]:
        try:
            name = repo["full_name"]
            if (
                repo.get("fork")
                or repo.get("archived")
                or repo.get("private")
                or repo.get("disabled")
                or not repo.get("description")
                or name.lower().startswith("mohammedfarhan2209-jpg/")
                or not re.fullmatch(r"[\w.-]+/[\w.-]+", name)
                or not 5 <= repo["stargazers_count"] <= 1000
            ):
                continue
            date = datetime.fromisoformat(repo["created_at"])
            if now - timedelta(days=30) <= date <= now:
                yield lead(
                    str(repo["id"]),
                    name,
                    "https://github.com/" + name,
                    date,
                    "Software",
                )
        except INVALID:
            continue


LAUNCH_COLLECTORS = {"hn": announcements, "github": new_projects}
