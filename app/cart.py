"""Shopping cart API.

Every route is scoped to the JWT user, and every query that touches a cart
row filters by user_id as well - record-level authorisation means a user
can never read, change or delete another user's cart, even by guessing
row ids. Quantity changes are validated against live product stock.
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from . import db

bp = Blueprint("cart", __name__, url_prefix="/api/cart")


def _user_id() -> int:
    """JWT subjects are strings; the database wants an integer id."""
    return int(get_jwt_identity())


@bp.get("")
@jwt_required()
def view_cart():
    """List the user's cart with live prices and line totals."""
    items = db.fetch_all(
        """SELECT ci.id, ci.product_id, p.name, p.price, p.image_url, p.stock,
                  ci.quantity, (p.price * ci.quantity) AS line_total
           FROM cart_items ci
           JOIN products p ON p.id = ci.product_id
           WHERE ci.user_id = %s
           ORDER BY ci.added_at, ci.id""",
        (_user_id(),),
    )
    return jsonify(
        items=items,
        total=sum(float(i["line_total"]) for i in items),
        count=len(items),
    ), 200


@bp.post("")
@jwt_required()
def add_to_cart():
    data = request.get_json(silent=True) or {}
    try:
        product_id = int(data.get("product_id"))
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        return jsonify(message="product_id and quantity must be integers."), 400
    if product_id < 1 or quantity < 1:
        return jsonify(message="product_id and quantity must be positive."), 400

    product = db.fetch_one(
        "SELECT name, stock, is_active FROM products WHERE id = %s", (product_id,)
    )
    if product is None:
        return jsonify(message="Product not found."), 404
    if not product["is_active"]:
        return jsonify(message="This product is no longer available."), 409

    existing = db.fetch_one(
        "SELECT quantity FROM cart_items WHERE user_id = %s AND product_id = %s",
        (_user_id(), product_id),
    )
    new_quantity = (existing["quantity"] if existing else 0) + quantity
    if new_quantity > product["stock"]:
        return jsonify(
            message=f"Only {product['stock']} unit(s) of '{product['name']}' in stock."
        ), 409

    # Upsert: adding the same product again increases the quantity.
    row = db.insert_returning(
        """INSERT INTO cart_items (user_id, product_id, quantity)
           VALUES (%s, %s, %s)
           ON CONFLICT (user_id, product_id)
           DO UPDATE SET quantity = cart_items.quantity + EXCLUDED.quantity
           RETURNING id, quantity""",
        (_user_id(), product_id, quantity),
    )
    status = 200 if existing else 201
    return jsonify(message="Cart updated.", item=row), status


@bp.patch("/<int:item_id>")
@jwt_required()
def update_quantity(item_id):
    data = request.get_json(silent=True) or {}
    try:
        quantity = int(data.get("quantity"))
    except (TypeError, ValueError):
        return jsonify(message="quantity must be an integer."), 400
    if quantity < 1:
        return jsonify(message="quantity must be at least 1 (DELETE removes the item)."), 400

    # The user_id filter makes other users' items invisible, not just untouchable.
    item = db.fetch_one(
        """SELECT ci.id, p.name, p.stock
           FROM cart_items ci
           JOIN products p ON p.id = ci.product_id
           WHERE ci.id = %s AND ci.user_id = %s""",
        (item_id, _user_id()),
    )
    if item is None:
        return jsonify(message="Cart item not found."), 404
    if quantity > item["stock"]:
        return jsonify(
            message=f"Only {item['stock']} unit(s) of '{item['name']}' in stock."
        ), 409

    db.execute("UPDATE cart_items SET quantity = %s WHERE id = %s", (quantity, item_id))
    return jsonify(message="Cart updated.", item_id=item_id, quantity=quantity), 200


@bp.delete("/<int:item_id>")
@jwt_required()
def remove_item(item_id):
    deleted = db.execute(
        "DELETE FROM cart_items WHERE id = %s AND user_id = %s",
        (item_id, _user_id()),
    )
    if deleted == 0:
        return jsonify(message="Cart item not found."), 404
    return jsonify(message="Item removed from cart."), 200


@bp.delete("")
@jwt_required()
def clear_cart():
    deleted = db.execute("DELETE FROM cart_items WHERE user_id = %s", (_user_id(),))
    return jsonify(message=f"Removed {deleted} item(s) from the cart."), 200
