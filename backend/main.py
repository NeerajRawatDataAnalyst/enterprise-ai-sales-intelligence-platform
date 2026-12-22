"""API entry point: uvicorn backend.main:create_app --factory"""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from agents.runtime import AgentError, ClaudeRunner
from backend import routes_admin, routes_ai, routes_auth, routes_data
from backend.state import build_state
from core.config import Settings, get_settings
from core.engine import Engine, QueryTimeout, ResultTooLarge, ensure_schema, make_engine
from core.logs import configure, request_id
from core.rbac import Forbidden
from pipelines.runner import PipelineBusy

log = logging.getLogger("api")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin", "Cache-Control": "no-store",
           "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"}


def create_app(settings: Settings | None = None, engine: Engine | None = None, claude: ClaudeRunner | None = None) -> FastAPI:
    s = settings or get_settings()
    s.check_api_auth()
    if s.deployed and s.mcp_url:
        s.check_mcp_auth()
    configure(s.log_level)
    engine = engine or make_engine(s)
    if engine.name == "duckdb":  # in the cloud the pipeline job owns the schema
        ensure_schema(engine)
    st = build_state(s, engine, claude)
    if s.auth_mode == "dev" and not s.deployed:
        st.users.seed_demo()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        engine.close()

    app = FastAPI(title="Enterprise AI Sales Intelligence Platform", version="1.0.0", lifespan=lifespan,
                  docs_url=None if s.deployed else "/api/docs", redoc_url=None, openapi_url=None if s.deployed else "/api/openapi.json")
    app.state.app = st

    @app.middleware("http")
    async def guard(request: Request, call_next):
        rid = uuid.uuid4().hex[:16]
        request_id.set(rid)
        t0 = time.perf_counter()
        # Browsers cannot add this header cross-site without a CORS preflight, which this API never grants.
        if request.method not in SAFE_METHODS and request.headers.get("x-requested-with") != "sales-portal":
            res = JSONResponse({"detail": "Missing request header."}, 403)
        else:
            try:
                res = await call_next(request)
            except Exception:
                log.exception("unhandled error")
                res = JSONResponse({"detail": "Something went wrong. Quote the request id if you report it.", "request_id": rid}, 500)
        for k, v in HEADERS.items():
            if not request.url.path.startswith("/api/docs") or k != "Content-Security-Policy":
                res.headers.setdefault(k, v)
        res.headers["X-Request-ID"] = rid
        log.info("request", extra={"fields": {"method": request.method, "path": request.url.path, "status": res.status_code, "ms": round((time.perf_counter() - t0) * 1000)}})
        return res

    def handler(status: int, message: str | None = None):
        async def handle(_: Request, exc: Exception) -> JSONResponse:
            return JSONResponse({"detail": message or str(exc)}, status)
        return handle

    app.add_exception_handler(Forbidden, handler(403))
    app.add_exception_handler(LookupError, handler(404))
    app.add_exception_handler(PipelineBusy, handler(409))
    app.add_exception_handler(ResultTooLarge, handler(413, "The result is too large. Narrow the filters."))
    app.add_exception_handler(AgentError, handler(502))
    app.add_exception_handler(QueryTimeout, handler(504, "The query took too long. Narrow the filters."))

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/ready", tags=["health"])
    def ready() -> JSONResponse:
        try:
            engine.query("SELECT 1 AS ok")
        except Exception:
            log.exception("warehouse is not reachable")
            return JSONResponse({"status": "unavailable"}, 503)
        return JSONResponse({"status": "ready"})

    for r in (routes_auth, routes_data, routes_ai, routes_admin):
        app.include_router(r.router)
    return app
