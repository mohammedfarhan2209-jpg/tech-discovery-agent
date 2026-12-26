import json
import logging
import os
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import db
from .discovery.status import report
from .graph import Scenario, simulate
from .intelligence.catalog import candidates
from .intelligence.ideas import ideas
from .intelligence.memory import timeline
from .intelligence.queue import reports
from .schedule_state import status as schedule_status


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TDA_")
    threshold: int = Field(default=75, ge=0, le=100)
    interval_hours: int = Field(default=6, ge=1, le=168)


settings = Settings()
allowed_hosts = ["localhost", "127.0.0.1"]
preview_host = os.environ.get("CODEX_PREVIEW_HOST", "")
if re.fullmatch(r"[a-z0-9-]+--preview\.chatgpt\.site", preview_host):
    allowed_hosts.append(preview_host)


async def security(request, call_next):
    private_mode = getattr(request.app.state, "private", False)
    response = await call_next(request)
    # Allow only the authenticated preview host to embed in the ChatGPT panel.
    ancestor = (
        "https://chatgpt.com"
        if preview_host and request.url.hostname == preview_host and not private_mode
        else "'none'"
    )
    response.headers.update(
        {
            "Content-Security-Policy": f"default-src 'self'; frame-ancestors {ancestor}; object-src 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "same-origin" if private_mode else "no-referrer",
            "Cache-Control": "no-store",
        }
    )
    logging.getLogger("uvicorn.error").info(
        json.dumps({"event": "request", "status": response.status_code})
    )
    return response


def health():
    return {
        "api": "ok",
        "mode": "simulation",
        "schedule": schedule_status()["scheduled"],
        "database": db.status(),
        "inference": False,
        **settings.model_dump(),
    }


def simulation(case: Scenario):
    return simulate(case)


dist = Path(__file__).resolve().parents[1] / "frontend/dist"


def build_app(access=None):
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    api.state.private = access is not None
    if access is None:
        api.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    else:
        api.middleware("http")(access)
    api.middleware("http")(security)
    api.get("/api/health")(health)
    api.get("/api/simulation/{case}")(simulation)
    api.get("/api/candidates")(candidates)
    api.get("/api/ideas")(ideas)
    api.get("/api/history/{candidate_id}")(timeline)
    api.get("/api/discovery/status")(report)
    api.get("/api/intelligence/{kind}")(reports)
    if dist.is_dir():
        api.mount("/", StaticFiles(directory=dist, html=True))
    return api


app = build_app()
