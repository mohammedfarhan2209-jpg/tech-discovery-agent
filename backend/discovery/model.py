import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import parse_qsl, urlencode, urlsplit

DOMAINS = {
    "Quantum": "quantum|qubit",
    "Robotics": "robot|robotics|robotic|humanoid",
    "Energy": "solar|fusion|battery|batteries|hydrogen|photovoltaic",
    "Biotechnology": "genome|genomics|biotech|protein|crispr|dna|rna",
    "Semiconductors": "chip|semiconductor|transistor|lithography|asic",
    "Space": "satellite|spacecraft|rocket|lunar",
    "Automotive": "automotive|vehicle|vehicles|autonomous driving",
    "Cybersecurity": "security|cryptography|encryption|cybersecurity|privacy",
    "Cloud": "cloud|kubernetes|serverless",
    "Hardware": "gpu|fpga|hardware|processor|cpu",
    "AI": "llm|llms|language models?|ai|neural|machine learning|transformer|reasoning|agents?|diffusion",
    "Software": "compiler|runtime|database|software|linux|programming",
}


def category(title, fallback="Other"):
    return next(
        (
            k
            for k, v in DOMAINS.items()
            if re.search(r"\b(?:" + v + r")\b", title, re.IGNORECASE)
        ),
        fallback,
    )


def canonical(url):
    if (
        not isinstance(url, str)
        or len(url) > 2048
        or re.search(r"[\s\\\x00-\x1f]", url)
    ):
        raise ValueError("bad link")
    u = urlsplit(url)
    if (
        u.scheme not in ("https", "http")
        or not u.hostname
        or u.username is not None
        or u.port is not None
        or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", u.hostname)
    ):
        raise ValueError("bad origin")
    query = urlencode(
        [
            (k, v)
            for k, v in parse_qsl(u.query, keep_blank_values=True)
            if not k.lower().startswith("utm_")
        ]
    )
    return u._replace(netloc=u.hostname, fragment="", query=query).geturl()


def paper_id(url):
    """Extract only a modern arXiv identifier. Never request the submitted URL."""
    match = re.fullmatch(
        r"https://(?:arxiv\.org/(?P<form>abs|pdf|html)/|doi\.org/10\.48550/(?i:arxiv)\.)"
        r"(?P<identifier>[0-9]{4}\.[0-9]{4,5}(?:v[1-9][0-9]*)?)(?P<suffix>\.pdf)?",
        url,
    )
    if not match or (match["suffix"] and match["form"] != "pdf"):
        return None
    return match["identifier"]


def project_release(url):
    match = re.fullmatch(
        r"https://github\.com/([A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100})"
        r"/releases/tag/([A-Za-z0-9_.+-]+)/?",
        url,
    )
    return match.groups() if match else None


@dataclass(frozen=True)
class Lead:
    key: str
    title: str
    url: str
    when: datetime
    domain: str

    def fingerprints(self):
        keys = ["url:" + self.url.removesuffix("/")]
        identifier = paper_id(self.url)
        if identifier:
            canonical_key = "url:https://arxiv.org/abs/" + identifier
            if canonical_key != keys[0]:
                keys.append(canonical_key)
        title = " ".join(unicodedata.normalize("NFKC", self.title).casefold().split())
        # Stable identifiers outrank a shared headline, even across revisions.
        strong_id = identifier or self.url.startswith(
            ("https://doi.org/", "https://github.com/")
        )
        if not strong_id and len(title) >= 32 and len(title.split()) >= 5:
            keys.append("title:" + title)
        return [sha256(k.encode()).hexdigest() for k in keys]


def lead(key, title, url, when, fallback="Other"):
    clean = " ".join(title.split())
    if (
        not clean
        or len(clean) > 600
        or not key
        or len(key) > 512
        or "\0" in clean + key
        or not when.tzinfo
        or when > datetime.now(UTC)
    ):
        raise ValueError("invalid record")
    return Lead(
        key, clean, canonical(url), when.astimezone(UTC), category(clean, fallback)
    )
