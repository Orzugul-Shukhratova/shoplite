"""Security tests: authorisation, record isolation, injection, headers and
rate limiting."""
import re

import pytest

from app import db
from conftest import auth

ADMIN_ROUTES = [
    ("get", "/api/admin/orders"),
    ("get", "/api/admin/stats"),
    ("patch", "/api/admin/orders/1/status"),
    ("post", "/api/products"),
    ("put", "/api/products/1"),
    ("delete", "/api/products/1"),
]


@pytest.mark.parametrize("method, url", ADMIN_ROUTES)
def test_admin_routes_need_a_token(client, method, url):
    assert getattr(client, method)(url, json={}).status_code == 401


@pytest.mark.parametrize("method, url", ADMIN_ROUTES)
def test_admin_routes_refuse_customers(client, new_customer, method, url):
    res = getattr(client, method)(url, headers=auth(new_customer["access_token"]), json={})
    assert res.status_code == 403


def test_admin_can_read_stats(client, admin_token):
    data = client.get("/api/admin/stats", headers=auth(admin_token)).get_json()
    assert {"revenue", "orders", "customers", "top_products"} <= set(data)


def test_customer_cannot_see_another_customers_order(client, new_customer, product, admin_token):
    h = auth(new_customer["access_token"])
    client.post("/api/cart", headers=h, json={"product_id": product["id"]})
    order_id = client.post("/api/orders", headers=h,
                           json={"shipping_address": "12 Main Street, Tashkent"}).get_json()["order_id"]

    email = f"snoop-{order_id}@shoplite.test"
    client.post("/api/auth/register", json={"name": "Snoop", "email": email, "password": "Secret123"})
    snoop = auth(client.post("/api/auth/login", json={"email": email, "password": "Secret123"})
                 .get_json()["access_token"])
    # 404 rather than 403, so order IDs belonging to others are not even confirmed.
    assert client.get(f"/api/orders/{order_id}", headers=snoop).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=snoop).status_code == 404
    # The admin can see it.
    assert client.get(f"/api/orders/{order_id}", headers=auth(admin_token)).status_code == 200


def test_admin_status_changes_follow_the_state_machine(client, new_customer, product, admin_token):
    h = auth(new_customer["access_token"])
    client.post("/api/cart", headers=h, json={"product_id": product["id"]})
    order_id = client.post("/api/orders", headers=h,
                           json={"shipping_address": "12 Main Street, Tashkent"}).get_json()["order_id"]
    url = f"/api/admin/orders/{order_id}/status"
    admin = auth(admin_token)
    assert client.patch(url, headers=admin, json={"status": "delivered"}).status_code == 409  # skips steps
    assert client.patch(url, headers=admin, json={"status": "bogus"}).status_code == 400
    for status in ("paid", "shipped", "delivered"):
        assert client.patch(url, headers=admin, json={"status": status}).status_code == 200
    assert client.patch(url, headers=admin, json={"status": "cancelled"}).status_code == 409  # final


def test_product_with_order_history_cannot_be_deleted(client, new_customer, product, admin_token):
    h = auth(new_customer["access_token"])
    client.post("/api/cart", headers=h, json={"product_id": product["id"]})
    client.post("/api/orders", headers=h, json={"shipping_address": "12 Main Street, Tashkent"})
    assert client.delete(f"/api/products/{product['id']}", headers=auth(admin_token)).status_code == 409


def test_sql_injection_in_search_is_treated_as_text(client):
    users_before = db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"]
    for payload in ("' OR '1'='1", "'; DROP TABLE users; --"):
        res = client.get("/api/products", query_string={"q": payload, "sort": "price; DROP TABLE users"})
        assert res.status_code == 200
        assert res.get_json()["products"] == []
    assert db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"] == users_before


def test_sql_injection_in_login_fails(client):
    res = client.post("/api/auth/login", json={"email": "admin@shoplite.test' --", "password": "x"})
    assert res.status_code == 401


def test_script_in_product_name_is_escaped_on_the_page(client, admin_token, product):
    name = "<script>alert('x')</script> Lamp"
    client.put(f"/api/products/{product['id']}", headers=auth(admin_token), json={"name": name})
    html = client.get(f"/products/{product['id']}").get_data(as_text=True)
    assert "<script>alert('x')</script>" not in html
    assert "&lt;script&gt;" in html


def test_security_headers_and_csp_nonce(client):
    res = client.get("/login")
    csp = res.headers["Content-Security-Policy"]
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    nonces = re.findall(r'<script nonce="([^"]+)"', res.get_data(as_text=True))
    assert nonces and f"'nonce-{nonces[0]}'" in csp
    # A fresh nonce on every response.
    assert client.get("/login").headers["Content-Security-Policy"] != csp


def test_oversized_body_is_rejected(client):
    res = client.post("/api/auth/login", data="x" * (1024 * 1024 + 1), content_type="application/json")
    assert res.status_code == 413


def test_login_is_rate_limited(client, rate_limited):
    codes = [client.post("/api/auth/login", json={"email": "nobody@shoplite.test", "password": "Wrong123"}).status_code
             for _ in range(6)]
    assert codes == [401] * 5 + [429]
    assert "Too many requests" in client.post("/api/auth/login", json={}).get_json()["message"]


def test_health_check_is_not_rate_limited(client, rate_limited):
    assert {client.get("/api/health").status_code for _ in range(10)} == {200}


# --- production configuration guard (no database needed) --------------------

def _production(**overrides):
    from app.config import ProductionConfig
    strong = "x" * 40
    attrs = {"SECRET_KEY": strong, "JWT_SECRET_KEY": strong, "DATABASE_URL": "", **overrides}
    return type("Cfg", (ProductionConfig,), attrs)


@pytest.mark.parametrize("key, value", [
    ("SECRET_KEY", "dev-only-not-for-production"),
    ("JWT_SECRET_KEY", "change-me-to-another-long-random-string"),
    ("JWT_SECRET_KEY", "short"),
    ("SECRET_KEY", ""),
])
def test_production_refuses_weak_secrets(key, value):
    from app import create_app
    with pytest.raises(RuntimeError, match=key):
        create_app(_production(**{key: value}, DATABASE_URL="postgresql://unused"))


def test_production_requires_a_database_url():
    from app import create_app
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app(_production())
