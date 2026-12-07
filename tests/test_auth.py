"""Functional tests for registration, login, tokens and sign-out."""
from app import db
from conftest import auth, login


def test_register_stores_a_hash_not_the_password(client, new_customer):
    row = db.fetch_one("SELECT password_hash, role FROM users WHERE email = %s", (new_customer["email"],))
    assert row["role"] == "customer"
    assert row["password_hash"].startswith("scrypt:")
    assert new_customer["password"] not in row["password_hash"]


def test_register_duplicate_email_is_409(client, new_customer):
    res = client.post("/api/auth/register", json={
        "name": "Someone", "email": new_customer["email"].upper(), "password": "Secret123"})
    assert res.status_code == 409


def test_register_invalid_payload_is_400_with_field_errors(client):
    res = client.post("/api/auth/register", json={"name": "", "email": "bad", "password": "x"})
    assert res.status_code == 400
    assert set(res.get_json()["errors"]) == {"name", "email", "password"}


def test_register_cannot_choose_admin_role(client):
    res = client.post("/api/auth/register", json={
        "name": "Mallory", "email": "mallory-role@shoplite.test", "password": "Secret123", "role": "admin"})
    assert res.status_code == 201
    assert res.get_json()["user"]["role"] == "customer"


def test_login_returns_tokens_and_user(client, new_customer):
    assert new_customer["access_token"] and new_customer["refresh_token"]
    assert new_customer["user"]["email"] == new_customer["email"]
    assert "password_hash" not in new_customer["user"]


def test_login_failures_share_one_message(client, new_customer):
    wrong_password = client.post("/api/auth/login", json={"email": new_customer["email"], "password": "Wrong123"})
    unknown_email = client.post("/api/auth/login", json={"email": "nobody@shoplite.test", "password": "Wrong123"})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.get_json() == unknown_email.get_json()


def test_me_requires_a_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_rejects_a_tampered_token(client, new_customer):
    token = new_customer["access_token"][:-4] + "abcd"
    assert client.get("/api/auth/me", headers=auth(token)).status_code in (401, 422)


def test_me_returns_the_current_user(client, new_customer):
    res = client.get("/api/auth/me", headers=auth(new_customer["access_token"]))
    assert res.status_code == 200
    assert res.get_json()["user"]["email"] == new_customer["email"]


def test_refresh_issues_a_new_access_token(client, new_customer):
    res = client.post("/api/auth/refresh", headers=auth(new_customer["refresh_token"]))
    assert res.status_code == 200
    assert client.get("/api/auth/me", headers=auth(res.get_json()["access_token"])).status_code == 200


def test_access_token_cannot_be_used_to_refresh(client, new_customer):
    res = client.post("/api/auth/refresh", headers=auth(new_customer["access_token"]))
    assert res.status_code in (401, 422)


def test_logout_revokes_the_refresh_token(client, new_customer):
    refresh = auth(new_customer["refresh_token"])
    assert client.post("/api/auth/logout", headers=refresh).status_code == 200
    res = client.post("/api/auth/refresh", headers=refresh)
    assert res.status_code == 401
    assert "revoked" in res.get_json()["message"].lower()
    # Signing in again still works.
    assert login(client, new_customer["email"], new_customer["password"])["access_token"]
