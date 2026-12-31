"""Domain errors, mapped to HTTP responses in one place."""

from __future__ import annotations


class DomainError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFound(DomainError):
    status, code = 404, "not_found"


class Unauthorized(DomainError):
    status, code = 401, "unauthorized"


class Forbidden(DomainError):
    status, code = 403, "forbidden"


class Conflict(DomainError):
    status, code = 409, "conflict"


class Invalid(DomainError):
    status, code = 422, "invalid"


class PlanLimit(DomainError):
    status, code = 402, "plan_limit"


class RateLimited(DomainError):
    status, code = 429, "rate_limited"


class NotConfigured(DomainError):
    """An integration needs credentials. The UI shows this as setup guidance, never as success."""

    status, code = 503, "integration_not_configured"


class ProviderError(DomainError):
    status, code = 502, "provider_error"
