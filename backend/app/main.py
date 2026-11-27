"""FastAPI application entry point. Run migrations first: `python -m app.cli migrate`."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from . import logging_config
from .config import get_settings
from .db import session_factory
from .routers import alerts, datasets, kpis, reports, system
from .security import BodySizeLimitMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware

log = logging.getLogger("dashboard.api")


def create_app() -> FastAPI:
    logging_config.configure()
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # KPI definitions are configuration, so they are loaded on startup (idempotent; existing rows untouched).
        from .services.seed import ensure_definitions
        try:
            with session_factory()() as s:
                ensure_definitions(s, settings)
        except Exception:  # noqa: BLE001 - the app must still start so /api/health can report
            log.error("definitions_load_failed")
        yield

    app = FastAPI(
        lifespan=lifespan, title=settings.app_name, version="1.0.0",
        description=("CSV ingestion → validation → semantic KPI engine → anomaly detection → grounded executive "
                     "summaries, with drill-down from every number to its source rows. Demo data is synthetic."))
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware, limit_per_minute=settings.rate_limit_per_minute)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "X-API-Key", "Idempotency-Key"])

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        errors = [{"loc": [str(x) for x in e.get("loc", [])], "msg": e.get("msg"), "type": e.get("type")}
                  for e in exc.errors()]
        return JSONResponse({"detail": "Validation failed", "errors": errors}, status_code=422)

    @app.exception_handler(SQLAlchemyError)
    async def db_handler(request: Request, exc: SQLAlchemyError):
        log.error("database_error", extra={"path": request.url.path})
        return JSONResponse({"detail": "Database error"}, status_code=503)

    @app.exception_handler(Exception)
    async def generic_handler(request: Request, exc: Exception):
        log.error("unhandled_error", extra={"path": request.url.path})
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    for r in (system, datasets, kpis, alerts, reports):
        app.include_router(r.router)
    return app


app = create_app()
