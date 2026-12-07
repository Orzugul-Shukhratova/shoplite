"""Shared pytest fixtures.

Database tests never touch the real tables: they run in a separate Postgres
schema (shoplite_test) on the same database, rebuilt from db/schema.sql and
db/seed.sql at the start of every run. search_path is set through the
connection string, so the application code runs unchanged.

Set TEST_DATABASE_URL to use a different database; otherwise the direct
DATABASE_URL_UNPOOLED from .env is used. Without either, database tests are
skipped and only the pure unit tests run.
"""
import os
import uuid
from pathlib import Path

import psycopg
import pytest

from app import create_app, db
from app.config import DevelopmentConfig
from app.security import limiter

ROOT = Path(__file__).resolve().parent.parent
TEST_SCHEMA = "shoplite_test"


def _test_url() -> str | None:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL_UNPOOLED")
    if not url:
        return None
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}options=-csearch_path%3D{TEST_SCHEMA}"


@pytest.fixture(scope="session")
def database_url():
    url = _test_url()
    if url is None:
        pytest.skip("No TEST_DATABASE_URL or DATABASE_URL_UNPOOLED set")
    with psycopg.connect(url) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE")
        conn.execute(f"CREATE SCHEMA {TEST_SCHEMA}")
        conn.execute((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
        conn.execute((ROOT / "db" / "seed.sql").read_text(encoding="utf-8"))
        conn.commit()
    return url


@pytest.fixture(scope="session")
def app(database_url):
    class TestConfig(DevelopmentConfig):
        # DEBUG stays on so Talisman does not redirect the plain-HTTP test client.
        TESTING = True
        DATABASE_URL = database_url

    application = create_app(TestConfig)
    # Off by default so many logins don't trip the limits; the rate_limited
    # fixture switches it on. (RATELIMIT_ENABLED=False would skip creating
    # the counter storage, so it is toggled here instead.)
    limiter.enabled = False
    yield application
    db.close_pool()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def rate_limited():
    """Turn rate limiting on for one test, with fresh counters."""
    limiter.enabled = True
    limiter.reset()
    yield
    limiter.enabled = False


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(client, email, password) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.get_json()
    return res.get_json()


@pytest.fixture()
def admin_token(client):
    return login(client, "admin@shoplite.test", "Admin123!")["access_token"]


@pytest.fixture()
def new_customer(client):
    """A freshly registered customer, so tests never share a cart."""
    email = f"user-{uuid.uuid4().hex[:10]}@shoplite.test"
    password = "Secret123"
    res = client.post("/api/auth/register", json={"name": "Test User", "email": email, "password": password})
    assert res.status_code == 201, res.get_json()
    tokens = login(client, email, password)
    return {"email": email, "password": password, **tokens}


@pytest.fixture()
def product(client, admin_token):
    """A fresh product with known stock, so stock assertions are exact."""
    res = client.post("/api/products", headers=auth(admin_token), json={
        "name": f"Test product {uuid.uuid4().hex[:8]}",
        "category_id": 1,
        "price": 10.00,
        "stock": 5,
    })
    assert res.status_code == 201, res.get_json()
    return res.get_json()["product"]
