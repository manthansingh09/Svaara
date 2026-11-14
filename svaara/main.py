"""Svaara application entry point: API + patient app + doctor portal."""
from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from . import models  # noqa: F401  (register tables)
from .api import infra, router
from .config import VERSION, get_settings
from .db import Base, SessionLocal, engine
from .scoring import QUESTIONNAIRE_SCHEMA

STATIC = os.path.join(os.path.dirname(__file__), "static")
log = logging.getLogger("svaara")


def bootstrap() -> None:
    s = get_settings()
    from .scoring.engine import load_calibration
    if load_calibration(s.calibration_file):
        log.info("Loaded scoring calibration from %s", s.calibration_file)
    if s.auto_create_tables:
        Base.metadata.create_all(engine)
    if s.admin_email and s.admin_password:
        from .models import Doctor
        from .security import hash_password
        from sqlalchemy.exc import IntegrityError
        with SessionLocal() as db:
            if not db.scalar(select(Doctor).where(Doctor.email == s.admin_email.lower())):
                db.add(Doctor(email=s.admin_email.lower(), full_name=s.admin_name,
                              password_hash=hash_password(s.admin_password), is_admin=True))
                try:
                    db.commit()
                    log.info("Created admin account %s", s.admin_email)
                except IntegrityError:  # another worker created it at the same moment
                    db.rollback()
    # atomic write: several workers may do this concurrently
    target = os.path.join(STATIC, "questionnaire.json")
    tmp = f"{target}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(QUESTIONNAIRE_SCHEMA, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, target)
    except OSError:
        log.warning("Could not write %s (read-only filesystem?)", target)


@asynccontextmanager
async def lifespan(_: FastAPI):
    bootstrap()
    yield


app = FastAPI(title="Svaara API", version=VERSION, lifespan=lifespan,
              description="Voice-based health screening: anaemia, respiratory, voice, depression and anxiety risk "
                          "indicators. Screening aid only - not a diagnostic device.",
              docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")

if get_settings().cors_list:
    app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_credentials=False,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "X-Patient-Code"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
    if not request.url.path.startswith("/api/docs"):
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
                                "connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'")
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):  # never leak stack traces to clients
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


app.include_router(infra)
app.include_router(router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def root():
    return FileResponse(os.path.join(STATIC, "index.html"))


@app.get("/screen", include_in_schema=False)
def screen():
    return FileResponse(os.path.join(STATIC, "screen.html"))


@app.get("/portal", include_in_schema=False)
def portal():
    return FileResponse(os.path.join(STATIC, "portal.html"))


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(os.path.join(STATIC, "manifest.webmanifest"), media_type="application/manifest+json")


@app.get("/api/docs", include_in_schema=False)
def api_docs():
    from fastapi.openapi.docs import get_swagger_ui_html
    return get_swagger_ui_html(openapi_url="/api/openapi.json", title="Svaara API",
                               swagger_js_url="/static/vendor/swagger/swagger-ui-bundle.js",
                               swagger_css_url="/static/vendor/swagger/swagger-ui.css",
                               swagger_favicon_url="/static/img/icon.svg")


@app.get("/docs", include_in_schema=False)
def docs_redirect():
    return RedirectResponse("/api/docs")
