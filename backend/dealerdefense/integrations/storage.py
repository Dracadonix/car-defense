"""Encrypted document storage and malware scanning."""

from __future__ import annotations

import socket
import struct
import uuid
from pathlib import Path

from ..core.config import get_settings
from ..core.security import decrypt, encrypt


def _path(key: str) -> Path:
    uuid.UUID(key)  # Keys are server-generated UUIDs; anything else cannot become a path.
    return Path(get_settings().storage_dir) / key[:2] / key


def put(data: bytes) -> str:
    key = str(uuid.uuid4())
    path = _path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encrypt(data))
    path.chmod(0o600)
    return key


def get(key: str) -> bytes:
    return decrypt(_path(key).read_bytes())


def delete(key: str) -> None:
    _path(key).unlink(missing_ok=True)


class ScanError(Exception):
    pass


def scan(data: bytes) -> tuple[str, str | None]:
    """Returns (clean | infected | not_scanned, signature) using ClamAV's INSTREAM protocol."""
    s = get_settings()
    if not s.clamav_host:
        return "not_scanned", None
    try:
        with socket.create_connection((s.clamav_host, s.clamav_port), timeout=30) as sock:
            sock.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 65536):
                chunk = data[i : i + 65536]
                sock.sendall(struct.pack("!L", len(chunk)) + chunk)
            sock.sendall(struct.pack("!L", 0))
            reply = b""
            while not reply.endswith(b"\0"):
                part = sock.recv(4096)
                if not part:
                    break
                reply += part
    except OSError as exc:
        raise ScanError("Malware scanner unavailable") from exc
    text = reply.rstrip(b"\0").decode(errors="replace")
    if text.endswith("OK"):
        return "clean", None
    if text.endswith("FOUND"):
        return "infected", text.removeprefix("stream: ").removesuffix(" FOUND")
    raise ScanError("Malware scanner returned an unexpected reply")
