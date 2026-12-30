"""Outbound HTTP for provider adapters. Only allow-listed hosts on public addresses are reachable.

User-supplied URLs are stored and displayed but never fetched, so SSRF needs two independent failures.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from typing import Any
from urllib.parse import urlsplit

import httpx

from .errors import ProviderError

ALLOWED_HOSTS = frozenset({"vpic.nhtsa.dot.gov", "api.nhtsa.gov", "api.marketcheck.com"})
MAX_BYTES = 10 * 1024 * 1024


class BlockedUrl(ProviderError):
    code = "blocked_url"


def check_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.username or parts.password or parts.port not in (None, 443):
        raise BlockedUrl("Outbound request blocked: only plain https URLs are allowed")
    host = (parts.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise BlockedUrl("Outbound request blocked: host is not an approved provider")
    if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
        return  # The egress proxy resolves names; the host allow-list above still applies.
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        raise ProviderError(f"Could not resolve {host}") from exc
    if any(not ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise BlockedUrl("Outbound request blocked: provider resolved to a private address")


def get_json(url: str, params: dict[str, Any] | None = None, *, provider: str, timeout: float = 15) -> Any:
    check_url(url)
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client, client.stream(
            "GET", url, params=params, headers={"User-Agent": "DealerDefense"}
        ) as resp:
            if resp.status_code in (401, 403):
                raise ProviderError(f"{provider} rejected the configured credentials or blocked the request")
            if resp.status_code == 429:
                raise ProviderError(f"{provider} rate limit reached")
            if resp.status_code != 200:
                raise ProviderError(f"{provider} returned HTTP {resp.status_code}")
            body = bytearray()
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ProviderError(f"{provider} response was too large")
        import json

        return json.loads(bytes(body))
    except httpx.HTTPError as exc:
        raise ProviderError(f"{provider} could not be reached") from exc
    except ValueError as exc:
        raise ProviderError(f"{provider} returned a malformed response") from exc
