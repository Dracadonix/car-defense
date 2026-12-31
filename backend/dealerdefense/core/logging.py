"""Structured JSON logging with redaction of personal data and secrets."""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)

_PATTERNS = [
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[ssn]"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[number]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"(?i)(api[_-]?key|token|password|secret|authorization)([\"']?\s*[:=]\s*[\"']?)[^\s\"'&,]+"), r"\1\2[redacted]"),
    (re.compile(r"\b(sk|rk|whsec)[-_][A-Za-z0-9_-]{8,}"), "[key]"),
]


def redact(text: str) -> str:
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact(record.getMessage()),
        }
        if rid := request_id_var.get():
            entry["request_id"] = rid
        if extra := getattr(record, "data", None):
            entry["data"] = json.loads(redact(json.dumps(extra, default=str)))
        if record.exc_info:
            entry["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(entry)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Provider keys travel in query strings; never let the HTTP client log URLs.
    for name in ("httpx", "httpcore", "httpx2", "anthropic", "stripe", "uvicorn.access"):
        logging.getLogger(name).setLevel(logging.WARNING)
