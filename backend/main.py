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
from .intelligence.memory import timeline
from .intelligence.queue import reports


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TDA_")
    threshold: int = Field(default=75, ge=0, le=100)
    interval_hours: int = Field(default=6, ge=1, le=168)


settings = Settings()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
allowed_hosts = ["localhost", "127.0.0.1"]
preview_host = os.environ.get("CODEX_PREVIEW_HOST", "")
if re.fullmatch(r"[a-z0-9-]+--preview\.chatgpt\.site", preview_host):
    allowed_hosts.append(preview_host)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)


@app.middleware("http")
async def security(request, call_next):
    response = await call_next(request)
    # Allow only the authenticated preview host to embed in the ChatGPT panel.
    ancestor = (
        "https://chatgpt.com"
        if preview_host and request.url.hostname == preview_host
        else "'none'"
    )
    response.headers.update(
        {
            "Content-Security-Policy": f"default-src 'self'; frame-ancestors {ancestor}; object-src 'none'; base-uri 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        }
    )
    logging.getLogger("uvicorn.error").info(
        json.dumps({"event": "request", "status": response.status_code})
    )
    return response


@app.get("/api/health")
def health():
    return {
        "api": "ok",
        "mode": "simulation",
        "schedule": False,
        "database": db.status(),
        "inference": False,
        **settings.model_dump(),
    }


@app.get("/api/simulation/{case}")
def simulation(case: Scenario):
    return simulate(case)


app.get("/api/history/{candidate_id}")(timeline)
app.get("/api/discovery/status")(report)
app.get("/api/intelligence/{kind}")(reports)

dist = Path(__file__).resolve().parents[1] / "frontend/dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True))
