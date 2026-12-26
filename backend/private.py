"""Single-owner HTTPS entry point. Run one process, with proxy headers disabled."""

import os
import re
import secrets
import stat
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.responses import HTMLResponse, RedirectResponse, Response

from .main import build_app, dist

TOKEN = Path(__file__).resolve().parents[1] / "secrets/dashboard_token"
COOKIE = "__Host-tda"
TTL = 8 * 3600
FORM = Path(__file__).with_name("login.html").read_text()


def read_token(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_size > 65
        ):
            raise ValueError("Expected a private, owner-only dashboard token file")
        token = stream.read().removesuffix(b"\n")
    if not re.fullmatch(rb"[0-9a-f]{64}", token):
        raise ValueError("Expected a 32-byte random token in lowercase hex")
    return token


class Access:
    def __init__(self, origin, token, clock=time.monotonic):
        url = urlsplit(origin)
        if (
            not re.fullmatch(
                r"https://[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[1-9]\d{0,4})?", origin
            )
            or url.port == 443
            or origin != "https://" + url.netloc
        ):
            raise ValueError(
                "Set TDA_ORIGIN to a single HTTPS origin, without path or default port"
            )
        self.origin = origin
        self.host = url.netloc
        self.token = token
        self.clock = clock
        self.sessions = {}
        self.failures = deque(maxlen=10)

    async def login(self, request):
        if request.headers.get("content-type") != "application/x-www-form-urlencoded":
            return Response(status_code=415)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 128:
                return Response(status_code=413)
            body.extend(chunk)
        now = self.clock()
        if len(self.failures) == 10 and now - self.failures[0] < 60:
            return Response(
                status_code=429,
                headers={"Retry-After": "60"},
                content="Too many attempts. Try again in a minute.",
            )
        if not secrets.compare_digest(body, b"token=" + self.token):
            self.failures.append(now)
            return HTMLResponse(
                FORM.replace(
                    "<!--error-->",
                    '<p role="alert">Check your access key and try again.</p>',
                ),
                401,
            )
        self.failures.clear()
        self.sessions.pop(request.cookies.get(COOKIE), None)
        if len(self.sessions) >= 8:
            del self.sessions[next(iter(self.sessions))]
        key = secrets.token_urlsafe(32)
        self.sessions[key] = now + TTL
        response = RedirectResponse("/", 303)
        response.set_cookie(
            COOKIE,
            key,
            max_age=TTL,
            secure=True,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    async def __call__(self, request, call_next):
        if request.scope["scheme"] != "https" or request.headers.getlist("host") != [
            self.host
        ]:
            return Response(status_code=400)
        path = request.url.path
        key = request.cookies.get(COOKIE)
        now = self.clock()
        for sid, expiry in list(self.sessions.items()):
            if now >= expiry:
                del self.sessions[sid]
        if request.method == "POST" and path in ("/auth/login", "/auth/logout"):
            if request.headers.getlist("origin") != [self.origin] or request.url.query:
                return Response(status_code=403)
            if path == "/auth/login":
                return await self.login(request)
            self.sessions.pop(key, None)
            response = RedirectResponse("/", 303)
            response.delete_cookie(
                COOKIE, path="/", secure=True, httponly=True, samesite="strict"
            )
            return response
        if request.method not in ("GET", "HEAD"):
            return Response(status_code=405)
        if path == "/login.css":
            return Response(
                Path(__file__).with_name("login.css").read_text(), media_type="text/css"
            )
        if key not in self.sessions:
            if path == "/":
                return HTMLResponse(FORM)
            return Response(status_code=401)
        if path == "/":
            index = (dist / "index.html").read_text()
            return HTMLResponse(index.replace("<body>", '<body data-private="true">'))
        if path == "/index.html":
            return RedirectResponse("/", 303)
        return await call_next(request)


def create_app():
    if not (dist / "index.html").is_file():
        raise RuntimeError("Build the dashboard before starting private access")
    return build_app(Access(os.environ.get("TDA_ORIGIN", ""), read_token(TOKEN)))
