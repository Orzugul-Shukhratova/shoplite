"""Orders API: checkout, order history, payment simulation, cancellation.

The checkout is the database's showcase (report section 4): one explicit
transaction that locks the product rows behind the cart (FOR UPDATE),
re-checks every stock level, inserts the order and its price-snapshotted
items, decrements stock and empties the cart - all or nothing. If any step
fails the transaction is rolled back and the database is left untouched.
"""
from uuid import uuid4

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required

from . import db
from .validation import validate_checkout

bp = Blueprint("orders", __name__, url_prefix="/api/orders")


def _user_id() -> int:
    return int(get_jwt_identity())


@bp.post("")
@jwt_required()
def checkout():
    """Turn the cart into a pending order (payment happens via /pay)."""
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(message="Expected a JSON body."), 400

    errors = validate_checkout(data)
    if errors:
        return jsonify(message="Validation failed.", errors=errors), 400

    address = str(data["shipping_address"]).strip()

    with db.get_conn() as conn:
        # FOR UPDATE OF p locks the product rows so a concurrent checkout
        # cannot sell the same last unit twice (lost-update prevention).
        rows = conn.execute(
            """SELECT ci.product_id, p.name, p.price, p.stock, ci.quantity
               FROM cart_items ci
               JOIN products p ON p.id = ci.product_id
               WHERE ci.user_id = %s
               FOR UPDATE OF p""",
            (_user_id(),),
        ).fetchall()

        if not rows:
            conn.rollback()
            return jsonify(message="Your cart is empty."), 400

        total = 0
        for product_id, name, price, stock, quantity in rows:
            if quantity > stock:
                conn.rollback()
                return jsonify(
                    message=f"'{name}' has only {stock} unit(s) left in stock."
                ), 409
            total += price * quantity

        order_id = conn.execute(
            """INSERT INTO orders (user_id, status, total, shipping_address)
               VALUES (%s, 'pending', %s, %s)
               RETURNING id""",
            (_user_id(), total, address),
        ).fetchone()[0]

        for product_id, name, price, stock, quantity in rows:
            conn.execute(
                """INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                   VALUES (%s, %s, %s, %s)""",
                (order_id, product_id, quantity, price),
            )

        # The WHERE guard is the second line of defence behind FOR UPDATE.
        for product_id, name, price, stock, quantity in rows:
            updated = conn.execute(
                "UPDATE products SET stock = stock - %s WHERE id = %s AND stock >= %s",
                (quantity, product_id, quantity),
            ).rowcount
            if updated != 1:
                conn.rollback()
                return jsonify(message=f"'{name}' sold out during checkout."), 409

        conn.execute("DELETE FROM cart_items WHERE user_id = %s", (_user_id(),))
        conn.commit()

    return jsonify(message="Order created.", order_id=order_id, total=float(total), status="pending"), 201


@bp.get("")
@jwt_required()
def my_orders():
    """The current user's order history, newest first."""
    orders = db.fetch_all(
        """SELECT o.id, o.status, o.total, o.shipping_address, o.created_at,
                  COUNT(oi.id) AS item_count, COALESCE(SUM(oi.quantity), 0) AS units
           FROM orders o
           LEFT JOIN order_items oi ON oi.order_id = o.id
           WHERE o.user_id = %s
           GROUP BY o.id
           ORDER BY o.created_at DESC, o.id DESC""",
        (_user_id(),),
    )
    return jsonify(orders=orders), 200


@bp.get("/<int:order_id>")
@jwt_required()
def order_detail(order_id):
    """Full order with items. Owners see their own; admins see any."""
    is_admin = get_jwt().get("role") == "admin"
    query = """SELECT o.id, o.user_id, u.email AS customer_email, o.status, o.total,
                      o.shipping_address, o.payment_ref, o.created_at
               FROM orders o
               JOIN users u ON u.id = o.user_id
               WHERE o.id = %s"""
    params = [order_id]
    if not is_admin:
        query += " AND o.user_id = %s"
        params.append(_user_id())

    order = db.fetch_one(query, tuple(params))
    if order is None:
        # Same 404 for missing orders and other people's orders: existence
        # of someone else's order is never revealed.
        return jsonify(message="Order not found."), 404

    items = db.fetch_all(
        """SELECT oi.product_id, p.name, p.image_url, oi.quantity, oi.unit_price,
                  (oi.quantity * oi.unit_price) AS line_total
           FROM order_items oi
           JOIN products p ON p.id = oi.product_id
           WHERE oi.order_id = %s
           ORDER BY oi.id""",
        (order_id,),
    )
    return jsonify(order=order, items=items), 200


@bp.post("/<int:order_id>/pay")
@jwt_required()
def pay(order_id):
    """Simulated payment gateway: approve and move pending -> paid."""
    order = db.fetch_one(
        "SELECT id, status FROM orders WHERE id = %s AND user_id = %s",
        (order_id, _user_id()),
    )
    if order is None:
        return jsonify(message="Order not found."), 404
    if order["status"] != "pending":
        return jsonify(
            message=f"Only pending orders can be paid (this one is '{order['status']}')."
        ), 409

    payment_ref = "SIM-" + uuid4().hex[:12].upper()
    db.execute(
        "UPDATE orders SET status = 'paid', payment_ref = %s WHERE id = %s",
        (payment_ref, order_id),
    )
    return jsonify(message="Payment accepted (simulated).", payment_ref=payment_ref, status="paid"), 200


@bp.post("/<int:order_id>/cancel")
@jwt_required()
def cancel(order_id):
    """Cancel a pending or paid order and put the stock back."""
    order = db.fetch_one(
        "SELECT id, status FROM orders WHERE id = %s AND user_id = %s",
        (order_id, _user_id()),
    )
    if order is None:
        return jsonify(message="Order not found."), 404
    if order["status"] not in ("pending", "paid"):
        return jsonify(
            message=f"Orders in status '{order['status']}' cannot be cancelled."
        ), 409

    with db.get_conn() as conn:
        updated = conn.execute(
            "UPDATE orders SET status = 'cancelled' WHERE id = %s AND status IN ('pending', 'paid')",
            (order_id,),
        ).rowcount
        if updated != 1:  # raced with another request; nothing was changed
            conn.rollback()
            return jsonify(message="Order cannot be cancelled anymore."), 409

        conn.execute(
            """UPDATE products p
               SET stock = p.stock + oi.quantity
               FROM order_items oi
               WHERE oi.order_id = %s AND oi.product_id = p.id""",
            (order_id,),
        )
        conn.commit()

    return jsonify(message="Order cancelled and stock restored.", status="cancelled"), 200
