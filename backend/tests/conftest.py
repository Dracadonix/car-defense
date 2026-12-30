from __future__ import annotations

import os
import re
import tempfile

import pytest

WORKER = os.environ.get("PYTEST_XDIST_WORKER", "main")
BASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://dealerdefense:dealerdefense@localhost:5432/dealerdefense_test")
DB_URL = f"{BASE_URL}_{WORKER}"

for key in [k for k in os.environ if k.startswith("DD_") or k.startswith("ANTHROPIC_")]:
    del os.environ[key]
os.environ |= {
    "DD_ENVIRONMENT": "test", "DD_DATABASE_URL": DB_URL, "DD_DEMO_DATA": "true", "DD_STORAGE_DIR": tempfile.mkdtemp(prefix="dd-test-"), "DD_NHTSA_ENABLED": "true",
    "DD_RATE_LIMIT_ENABLED": "false", "DD_LOG_LEVEL": "ERROR",
}

import psycopg  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text, update  # noqa: E402

from dealerdefense import cli  # noqa: E402
from dealerdefense.api.app import app  # noqa: E402
from dealerdefense.core.cache import get_store  # noqa: E402
from dealerdefense.core.config import get_settings  # noqa: E402
from dealerdefense.core.db import Base, get_engine, session_factory  # noqa: E402
from dealerdefense.integrations import email  # noqa: E402
from dealerdefense.models import Subscription  # noqa: E402
from dealerdefense.services import usage  # noqa: E402

PASSWORD = "correct horse battery 9"


@pytest.fixture(scope="session", autouse=True)
def database():
    admin_url, name = BASE_URL.replace("+psycopg", ""), DB_URL.rsplit("/", 1)[1]
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{name}"')
    command.upgrade(Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini")), "head")
    yield
    get_engine().dispose()


@pytest.fixture(autouse=True)
def clean(database):
    with get_engine().begin() as conn:
        conn.execute(text("SET LOCAL dealerdefense.allow_audit_purge = 'on'"))
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    cli.seed()
    get_store().clear()
    email.dev_outbox.clear()
    usage.llm_factory = None
    yield
    usage.llm_factory = None


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()

    def change(**values):
        for k, v in values.items():
            monkeypatch.setattr(s, k, v)

    return change


@pytest.fixture
def db():
    with session_factory()() as session:
        yield session


class Api:
    """A signed-in browser: keeps the cookie and sends the CSRF header."""

    def __init__(self, address: str) -> None:
        self.http = TestClient(app, raise_server_exceptions=False)
        self.email = address
        self.csrf = ""
        self.id = ""

    def signup(self) -> Api:
        r = self.http.post("/api/auth/register", json={"email": self.email, "password": PASSWORD, "full_name": "Test Buyer"})
        assert r.status_code == 202, r.text
        token = re.search(r"/verify#(\S+)", email.dev_outbox[-1].get_content()).group(1)
        assert self.http.post("/api/auth/verify", json={"token": token}).status_code == 200
        return self.login()

    def login(self) -> Api:
        r = self.http.post("/api/auth/login", json={"email": self.email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        self.csrf, self.id = r.json()["csrf_token"], r.json()["user"]["id"]
        return self

    def call(self, method: str, path: str, expect: int | None = None, **kw):
        headers = {"X-CSRF-Token": self.csrf, **kw.pop("headers", {})}
        r = self.http.request(method, f"/api{path}", headers=headers, **kw)
        if expect is not None:
            assert r.status_code == expect, f"{method} {path}: {r.status_code} {r.text}"
        return r

    def get(self, path, expect=200, **kw):
        return self.call("GET", path, expect, **kw).json()

    def post(self, path, json=None, expect=None, **kw):
        r = self.call("POST", path, expect, json=json, **kw)
        assert expect is not None or r.status_code < 300, f"POST {path}: {r.status_code} {r.text}"
        return r.json()

    def plan(self, code: str) -> Api:
        with session_factory()() as s:
            s.execute(update(Subscription).where(Subscription.user_id == self.id).values(plan_code=code))
            s.commit()
        return self


@pytest.fixture
def user() -> Api:
    return Api("buyer@example.com").signup()


@pytest.fixture
def pro(user) -> Api:
    return user.plan("pro")


@pytest.fixture
def other() -> Api:
    return Api("other@example.com").signup().plan("pro")


@pytest.fixture
def anon() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)
