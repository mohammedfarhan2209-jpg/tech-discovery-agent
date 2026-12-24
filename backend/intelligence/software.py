"""Read public project metadata only. Never retrieve repository files or run code."""

import json
import re
from datetime import datetime
from urllib.parse import quote

from .policy import Document

PROJECT = re.compile(r"([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})")
EXCLUDED = "mohammedfarhan2209-jpg"


def software(row, get):
    source, key, title, url, event = row
    if source != "github":
        return None
    if re.fullmatch(r"[1-9][0-9]{0,18}", key):
        match = PROJECT.fullmatch(title)
        if (
            not match
            or match[1].lower() == EXCLUDED
            or match[2] in {".", ".."}
            or url != "https://github.com/" + title
        ):
            return None
        repo = json.loads(get("github", "/repos/" + title))
        if (
            str(repo["id"]) != key
            or repo["full_name"] != title
            or repo["html_url"] != url
            or repo["owner"]["login"] != match[1]
            or repo["private"] is not False
            or repo["archived"]
            or repo["fork"]
            or repo.get("disabled")
            or datetime.fromisoformat(repo["created_at"]) != event
        ):
            return None
        # Creation time does not establish a feature launch or announcement.
        return Document(
            title=title,
            url=url,
            date=event,
            authors=[match[1]],
            body="",
            kind="metadata",
        )
    if not re.fullmatch(r"release-[1-9][0-9]{0,18}", key):
        return None
    item = json.loads(get("github", "/repos/ollama/ollama/releases/" + key[8:]))
    tag = item["tag_name"]
    if (
        str(item["id"]) != key[8:]
        or item["html_url"] != url
        or title != "Ollama " + tag
        or url != "https://github.com/ollama/ollama/releases/tag/" + quote(tag, safe="")
        or item["draft"]
        or item["prerelease"]
        or datetime.fromisoformat(item["published_at"]) != event
    ):
        return None
    text = re.sub(r"https?://\S+", "[link]", item["body"] or "")
    return Document(
        url=url,
        title=title,
        authors=["Ollama"],
        date=event,
        body="\n".join(notes(text))[:3000],
        kind="primary",
    )


def notes(body):
    """Remove presentation markup, contributor attribution and link destinations."""
    lines = []
    for line in body.splitlines():
        line = line.strip().lstrip("*- ").strip()
        if not line or line.startswith(("#", "Full Changelog", "[link]")):
            continue
        line = re.sub(r"\s+by @[\w-]+.*$", "", line)
        lines.append(line)
    return lines


def maintenance(body):
    changes = notes(body)
    return bool(changes) and all(
        re.match(
            r"^(?:[\w./-]+:\s*)?(?:fix(?:es|ed)?|bump|chore|docs?|typo|refactor|update dependencies|maintenance)\b",
            line,
            re.IGNORECASE,
        )
        and not re.search(
            r"\b(?:introduce|launch|new feature|breakthrough|add support)\b",
            line,
            re.IGNORECASE,
        )
        for line in changes
    )


def compare_release(doc, get):
    """Compare official notes. A change to wording never proves a technical gain."""
    releases = json.loads(get("github", "/repos/ollama/ollama/releases?per_page=20"))
    earlier = []
    for item in releases:
        if item["draft"] or item["prerelease"] or not item.get("published_at"):
            continue
        tag = item["tag_name"]
        date = datetime.fromisoformat(item["published_at"])
        if date >= doc.date or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
            continue
        if item["html_url"] != "https://github.com/ollama/ollama/releases/tag/" + tag:
            continue
        earlier.append((date, item))
    if not earlier:
        return None
    date, previous = max(earlier, key=lambda x: x[0])
    prior = {line.casefold() for line in notes(previous.get("body") or "")}
    current = notes(doc.body)
    if not prior or not current:
        return None
    shared = sum(line.casefold() in prior for line in current)
    return {
        "baseline": previous["tag_name"],
        "url": previous["html_url"],
        "date": date.isoformat(),
        "current_lines": len(current),
        "repeated_lines": shared,
        "scope": "Release note overlap only. Same publisher.",
    }
