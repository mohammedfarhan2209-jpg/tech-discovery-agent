import time
from email.utils import parsedate_to_datetime
from hashlib import sha256

import httpx

from .sources import RECENT_AI, ROOTS


class Deferred(Exception):
    pass


MAX_ATTEMPTS = {"papers": 6, "hn": 30, "github": 6, "arxiv": 6, "crossref": 3}


class Fetch:
    def __init__(self, name, state, client, pause):
        self.name = name
        self.client = client
        self.pause = pause
        self.count = 0
        self.validators = state.setdefault("validators", {})
        if len(self.validators) > 32:
            self.validators.clear()

    def __call__(self, path, cache=True):
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError
        root = "papers" if self.name == "arxiv" and path == RECENT_AI else self.name
        key = sha256(path.encode()).hexdigest()
        headers = {}
        if cache and key in self.validators:
            headers["If-None-Match"] = self.validators[key]
        for attempt in range(3):
            if self.count >= MAX_ATTEMPTS[self.name]:
                raise Deferred
            if self.count:
                time.sleep(
                    {
                        "papers": 3.2,
                        "arxiv": 3.2,
                        "github": 2,
                        "hn": 0.25,
                        "crossref": 2,
                    }[self.name]
                )
            self.count += 1
            try:
                with self.client.stream(
                    "GET",
                    ROOTS[root] + path,
                    headers=headers,
                    follow_redirects=False,
                ) as r:
                    if r.status_code in (403, 429) or (
                        r.status_code == 503 and "retry-after" in r.headers
                    ):
                        retry = r.headers.get("retry-after", "3600")
                        try:
                            delay = int(retry)
                        except ValueError:
                            try:
                                delay = (
                                    parsedate_to_datetime(retry).timestamp()
                                    - time.time()
                                )
                            except (ValueError, TypeError, OverflowError):
                                delay = 3600
                        self.pause(max(3600, delay))
                        raise Deferred
                    if r.headers.get("x-ratelimit-remaining") == "0":
                        self.pause(
                            max(
                                3600,
                                int(r.headers.get("x-ratelimit-reset", "0"))
                                - time.time(),
                            )
                        )
                        raise Deferred
                    if r.status_code == 304 and headers:
                        return None
                    if r.status_code >= 500 and attempt < 2:
                        time.sleep(2**attempt)
                        continue
                    r.raise_for_status()
                    data = bytearray()
                    for block in r.iter_bytes(65536):
                        data.extend(block)
                        if len(data) > 4_000_000:
                            raise ValueError("size")
                    etag = r.headers.get("etag", "")
                    if (
                        cache
                        and etag.isascii()
                        and etag.isprintable()
                        and 0 < len(etag) < 256
                    ):
                        self.validators[key] = etag
                    else:
                        self.validators.pop(key, None)
                    return bytes(data)
            except httpx.TransportError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
