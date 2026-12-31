from __future__ import annotations

import logging
from typing import Any, cast

import sentry_sdk
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

from .. import registry  # noqa: F401 - registers job handlers
from ..core.config import get_settings
from ..core.errors import DomainError
from ..core.logging import configure_logging
from .middleware import GuardMiddleware
from .routes import account, admin, analysis, authentication, billing, documents, meta, negotiations, vehicles

log = logging.getLogger(__name__)


def _scrub(event, _hint):
    event.pop("request", None)
    event.pop("user", None)
    return event


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging(s.log_level)
    if s.sentry_dsn:
        off: Any = {"mode": "off"}
        sentry_sdk.init(
            dsn=s.sentry_dsn.get_secret_value(), environment=s.environment, before_send=_scrub, max_request_body_size="never",
            # Newer Sentry SDKs collect most data unless told otherwise. Documents and messages must never leave this way.
            data_collection=cast(Any, {
                "user_info": False, "cookies": off, "http_headers": {"request": off}, "http_bodies": [], "url_query_params": off,
                "gen_ai": {"inputs": False, "outputs": False}, "database_query_data": False, "queues": False, "stack_frame_variables": False,
            }),
        )
    app = FastAPI(
        title="DealerDefense API", version="0.1.0", docs_url=None if s.is_production else "/api/docs", redoc_url=None, openapi_url=None if s.is_production else "/api/openapi.json",
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[h.strip() for h in s.allowed_hosts.split(",") if h.strip()])
    app.add_middleware(GuardMiddleware)

    @app.exception_handler(DomainError)
    def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        headers = {"Retry-After": "60"} if exc.status == 429 else None
        return JSONResponse({"error": {"code": exc.code, "message": exc.message, "details": exc.details}}, exc.status, headers)

    @app.exception_handler(RequestValidationError)
    def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Input values are left out, because they can hold passwords or personal data.
        fields = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"].removeprefix("Value error, ")} for e in exc.errors()]
        first = fields[0] if fields else {"field": "", "message": "Invalid input"}
        text = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
        return JSONResponse({"error": {"code": "invalid", "message": text, "details": {"fields": fields}}}, 422)

    for module in (meta, authentication, account, vehicles, analysis, negotiations, documents, billing, admin):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
