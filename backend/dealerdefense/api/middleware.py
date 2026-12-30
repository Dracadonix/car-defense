from __future__ import annotations

import logging
import time
import uuid
from urllib.parse import urlsplit

import sentry_sdk
from prometheus_client import Counter, Histogram
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ..core.config import get_settings
from ..core.db import session_factory
from ..core.logging import redact, request_id_var
from ..models import ErrorEvent

log = logging.getLogger("dealerdefense.access")
REQUESTS = Counter("dd_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("dd_http_request_seconds", "HTTP request duration", ["route"])

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}


class _TooLarge(Exception):
    pass


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status)


class GuardMiddleware:
    """Request ids, body limits, origin checks, security headers, metrics and access logs."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        settings = get_settings()
        headers = Headers(scope=scope)
        rid = uuid.uuid4().hex
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status = 500
        started = False
        limit = settings.max_upload_mb * 1024 * 1024 + 64 * 1024 if scope["path"] == "/api/documents" else 1024 * 1024
        seen = 0

        async def limited_receive() -> Message:
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > limit:
                    raise _TooLarge
            return msg

        async def wrapped_send(msg: Message) -> None:
            nonlocal status, started
            if msg["type"] == "http.response.start":
                status, started = msg["status"], True
                out = MutableHeaders(scope=msg)
                for k, v in SECURITY_HEADERS.items():
                    if k not in out:
                        out[k] = v
                if settings.is_production:
                    out["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
                out["X-Request-ID"] = rid
            await send(msg)

        try:
            length = headers.get("content-length", "")
            origin = headers.get("origin")
            if length.isdigit() and int(length) > limit:
                await _error(413, "too_large", "The request is too large")(scope, receive, wrapped_send)
            elif scope["method"] not in ("GET", "HEAD", "OPTIONS") and origin and not _same_origin(origin, settings.app_url):
                await _error(403, "bad_origin", "Requests from this site are not allowed")(scope, receive, wrapped_send)
            else:
                await self.app(scope, limited_receive, wrapped_send)
        except _TooLarge:
            if not started:
                await _error(413, "too_large", "The request is too large")(scope, receive, wrapped_send)
        except Exception as exc:  # noqa: BLE001 - handled here so error replies keep their headers and request id
            _store_error(scope, exc)
            if started:
                raise
            body = {"error": {"code": "internal", "message": "Something went wrong on our side. Try again.", "request_id": rid}}
            await JSONResponse(body, 500)(scope, receive, wrapped_send)
        finally:
            took = time.perf_counter() - start
            route = getattr(scope.get("route"), "path", "unmatched")
            REQUESTS.labels(scope["method"], route, str(status)).inc()
            LATENCY.labels(route).observe(took)
            log.info("request", extra={"data": {"method": scope["method"], "route": route, "status": status, "ms": round(took * 1000)}})
            request_id_var.reset(token)


def _store_error(scope: Scope, exc: Exception) -> None:
    log.error("unhandled error", exc_info=exc)
    if sentry_sdk.is_initialized():
        sentry_sdk.capture_exception(exc)
    route = getattr(scope.get("route"), "path", "unmatched")
    try:
        with session_factory()() as db:
            db.add(ErrorEvent(request_id=request_id_var.get(), location=f"{scope['method']} {route}"[:200], error_type=type(exc).__name__[:120], message=redact(str(exc))[:500]))
            db.commit()
    except Exception:  # noqa: BLE001 - the original error matters more
        log.warning("could not store the error event")


def _same_origin(origin: str, app_url: str) -> bool:
    a, b = urlsplit(origin), urlsplit(app_url)
    return (a.scheme, a.netloc) == (b.scheme, b.netloc)
