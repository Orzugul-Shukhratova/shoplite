"""Functional tests for the catalogue, cart, checkout and orders."""
from app import db
from conftest import auth


def stock_of(product_id):
    return db.fetch_one("SELECT stock FROM products WHERE id = %s", (product_id,))["stock"]


def buy(client, token, product_id, quantity=1):
    """Put a product in the cart and check out; returns the checkout response."""
    assert client.post("/api/cart", headers=auth(token),
                       json={"product_id": product_id, "quantity": quantity}).status_code in (200, 201)
    return client.post("/api/orders", headers=auth(token), json={"shipping_address": "12 Main Street, Tashkent"})


# --- catalogue -------------------------------------------------------------

def test_catalogue_is_public_and_paginated(client):
    data = client.get("/api/products?per_page=5").get_json()
    assert len(data["products"]) == 5
    assert data["total"] >= 12 and data["total_pages"] >= 3


def test_search_and_category_filter(client):
    data = client.get("/api/products?category=Books").get_json()
    assert data["products"] and all(p["category_name"] == "Books" for p in data["products"])
    data = client.get("/api/products?q=keyboard").get_json()
    assert any("Keyboard" in p["name"] for p in data["products"])


def test_price_filter_must_be_numeric(client):
    assert client.get("/api/products?min_price=cheap").status_code == 400


def test_unknown_product_is_404(client):
    assert client.get("/api/products/999999").status_code == 404
    assert client.get("/products/999999").status_code == 404


def test_hidden_products_are_not_listed_for_customers(client, admin_token, product):
    client.put(f"/api/products/{product['id']}", headers=auth(admin_token), json={"is_active": False})
    names = [p["name"] for p in client.get(f"/api/products?q={product['name']}").get_json()["products"]]
    assert product["name"] not in names


# --- cart ------------------------------------------------------------------

def test_cart_requires_login(client):
    assert client.get("/api/cart").status_code == 401


def test_cart_add_update_remove(client, new_customer, product):
    h = auth(new_customer["access_token"])
    item = client.post("/api/cart", headers=h, json={"product_id": product["id"], "quantity": 2}).get_json()["item"]
    cart = client.get("/api/cart", headers=h).get_json()
    assert cart["count"] == 1 and cart["total"] == 20.0

    assert client.patch(f"/api/cart/{item['id']}", headers=h, json={"quantity": 3}).status_code == 200
    assert client.get("/api/cart", headers=h).get_json()["total"] == 30.0

    assert client.delete(f"/api/cart/{item['id']}", headers=h).status_code == 200
    assert client.get("/api/cart", headers=h).get_json()["count"] == 0


def test_cart_refuses_more_than_stock(client, new_customer, product):
    res = client.post("/api/cart", headers=auth(new_customer["access_token"]),
                      json={"product_id": product["id"], "quantity": 6})
    assert res.status_code == 409


def test_cart_rejects_bad_quantities(client, new_customer, product):
    h = auth(new_customer["access_token"])
    assert client.post("/api/cart", headers=h, json={"product_id": product["id"], "quantity": 0}).status_code == 400
    assert client.post("/api/cart", headers=h, json={"product_id": "x"}).status_code == 400


def test_customers_cannot_touch_each_others_cart_items(client, new_customer, product, admin_token):
    h = auth(new_customer["access_token"])
    item = client.post("/api/cart", headers=h, json={"product_id": product["id"]}).get_json()["item"]
    other = client.post("/api/auth/register", json={
        "name": "Other", "email": f"other-{item['id']}@shoplite.test", "password": "Secret123"})
    other_token = client.post("/api/auth/login", json={
        "email": other.get_json()["user"]["email"], "password": "Secret123"}).get_json()["access_token"]
    assert client.delete(f"/api/cart/{item['id']}", headers=auth(other_token)).status_code == 404
    assert client.get("/api/cart", headers=h).get_json()["count"] == 1


# --- checkout and orders ---------------------------------------------------

def test_checkout_creates_order_takes_stock_and_empties_cart(client, new_customer, product):
    h = auth(new_customer["access_token"])
    res = buy(client, new_customer["access_token"], product["id"], 2)
    assert res.status_code == 201
    assert res.get_json()["total"] == 20.0
    assert stock_of(product["id"]) == 3
    assert client.get("/api/cart", headers=h).get_json()["count"] == 0

    order_id = res.get_json()["order_id"]
    detail = client.get(f"/api/orders/{order_id}", headers=h).get_json()
    assert detail["order"]["status"] == "pending"
    assert detail["items"][0]["unit_price"] == 10.0


def test_checkout_with_empty_cart_is_400(client, new_customer):
    res = client.post("/api/orders", headers=auth(new_customer["access_token"]),
                      json={"shipping_address": "12 Main Street, Tashkent"})
    assert res.status_code == 400


def test_order_price_is_a_snapshot(client, new_customer, product, admin_token):
    order_id = buy(client, new_customer["access_token"], product["id"]).get_json()["order_id"]
    client.put(f"/api/products/{product['id']}", headers=auth(admin_token), json={"price": 99})
    detail = client.get(f"/api/orders/{order_id}", headers=auth(new_customer["access_token"])).get_json()
    assert detail["items"][0]["unit_price"] == 10.0


def test_pay_then_cancel_restores_stock(client, new_customer, product):
    h = auth(new_customer["access_token"])
    order_id = buy(client, new_customer["access_token"], product["id"], 2).get_json()["order_id"]
    assert client.post(f"/api/orders/{order_id}/pay", headers=h).get_json()["status"] == "paid"
    assert client.post(f"/api/orders/{order_id}/pay", headers=h).status_code == 409  # cannot pay twice
    assert client.post(f"/api/orders/{order_id}/cancel", headers=h).status_code == 200
    assert stock_of(product["id"]) == 5
    assert client.post(f"/api/orders/{order_id}/cancel", headers=h).status_code == 409


def test_order_history_lists_only_my_orders(client, new_customer, product):
    order_id = buy(client, new_customer["access_token"], product["id"]).get_json()["order_id"]
    orders = client.get("/api/orders", headers=auth(new_customer["access_token"])).get_json()["orders"]
    assert [o["id"] for o in orders] == [order_id]
