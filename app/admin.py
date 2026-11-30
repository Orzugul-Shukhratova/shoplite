"""Admin API: order management and dashboard statistics.

Order statuses form a small state machine (ALLOWED_TRANSITIONS): pending
becomes paid through the payment simulation, an admin moves paid orders to
shipped and delivered, and active orders can be cancelled. Cancelling - by
admin or customer - restores product stock in the same transaction.
"""
import math

from flask import Blueprint, jsonify, request

from . import db
from .guards import admin_required

bp = Blueprint("admin", __name__, url_prefix="/api/admin")

ALLOWED_TRANSITIONS = {
    "pending": {"paid", "cancelled"},
    "paid": {"shipped", "cancelled"},
    "shipped": {"delivered", "cancelled"},
    "delivered": set(),
    "cancelled": set(),
}


def _restock(conn, order_id):
    """Put the ordered quantities back into stock (inside a transaction)."""
    conn.execute(
        """UPDATE products p
           SET stock = p.stock + oi.quantity
           FROM order_items oi
           WHERE oi.order_id = %s AND oi.product_id = p.id""",
        (order_id,),
    )


@bp.get("/orders")
@admin_required
def list_orders():
    """All orders in the store, newest first, optionally filtered by status."""
    conditions, params = [], []

    status = (request.args.get("status") or "").strip().lower()
    if status:
        if status not in ALLOWED_TRANSITIONS:
            return jsonify(
                message=f"status filter must be one of: {', '.join(sorted(ALLOWED_TRANSITIONS))}."
            ), 400
        conditions.append("o.status = %s")
        params.append(status)

    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(50, max(1, int(request.args.get("per_page", 12))))
    except ValueError:
        return jsonify(message="page and per_page must be integers."), 400

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    total = db.fetch_one(
        "SELECT COUNT(*) AS n FROM orders o" + where, tuple(params)
    )["n"]

    orders = db.fetch_all(
        """SELECT o.id, o.user_id, u.email AS customer_email, o.status, o.total,
                  o.created_at
           FROM orders o
           JOIN users u ON u.id = o.user_id
           """ + where + " ORDER BY o.created_at DESC, o.id DESC LIMIT %s OFFSET %s",
        (*params, per_page, (page - 1) * per_page),
    )
    return jsonify(
        orders=orders,
        page=page,
        per_page=per_page,
        total=total,
        total_pages=max(1, math.ceil(total / per_page)),
    ), 200


@bp.patch("/orders/<int:order_id>/status")
@admin_required
def set_status(order_id):
    """Move an order through its state machine."""
    data = request.get_json(silent=True) or {}
    new_status = str(data.get("status") or "").strip().lower()
    if new_status not in ALLOWED_TRANSITIONS:
        return jsonify(
            message=f"status must be one of: {', '.join(sorted(ALLOWED_TRANSITIONS))}."
        ), 400

    order = db.fetch_one("SELECT id, status FROM orders WHERE id = %s", (order_id,))
    if order is None:
        return jsonify(message="Order not found."), 404

    current = order["status"]
    if new_status not in ALLOWED_TRANSITIONS[current]:
        return jsonify(
            message=f"Cannot move an order from '{current}' to '{new_status}'."
        ), 409

    with db.get_conn() as conn:
        updated = conn.execute(
            "UPDATE orders SET status = %s WHERE id = %s AND status = %s",
            (new_status, order_id, current),
        ).rowcount
        if updated != 1:  # raced with another change; state may have moved on
            conn.rollback()
            return jsonify(message="Order status changed concurrently, retry."), 409
        if new_status == "cancelled":
            _restock(conn, order_id)
        conn.commit()

    return jsonify(message="Order updated.", order_id=order_id, status=new_status), 200


@bp.get("/stats")
@admin_required
def stats():
    """Aggregates for the dashboard (Chart.js consumes these on Day 3)."""
    headline = db.fetch_one(
        """SELECT COALESCE(SUM(total), 0) AS revenue, COUNT(*) AS orders
           FROM orders WHERE status <> 'cancelled'"""
    )
    customers = db.fetch_one("SELECT COUNT(*) AS n FROM users WHERE role = 'customer'")["n"]
    catalogue = db.fetch_one(
        """SELECT COUNT(*) AS products,
                  COALESCE(SUM(CASE WHEN stock < 10 THEN 1 ELSE 0 END), 0) AS low_stock
           FROM products WHERE is_active"""
    )
    top_products = db.fetch_all(
        """SELECT p.name, SUM(oi.quantity) AS units, SUM(oi.quantity * oi.unit_price) AS revenue
           FROM order_items oi
           JOIN orders o ON o.id = oi.order_id AND o.status <> 'cancelled'
           JOIN products p ON p.id = oi.product_id
           GROUP BY p.name
           ORDER BY units DESC
           LIMIT 5"""
    )
    revenue_by_day = db.fetch_all(
        """SELECT DATE(o.created_at) AS day, SUM(o.total) AS revenue
           FROM orders o
           WHERE o.status <> 'cancelled' AND o.created_at >= now() - INTERVAL '14 days'
           GROUP BY day
           ORDER BY day"""
    )
    sales_by_category = db.fetch_all(
        """SELECT c.name AS category, SUM(oi.quantity * oi.unit_price) AS revenue
           FROM order_items oi
           JOIN orders o ON o.id = oi.order_id AND o.status <> 'cancelled'
           JOIN products p ON p.id = oi.product_id
           JOIN categories c ON c.id = p.category_id
           GROUP BY c.name
           ORDER BY revenue DESC"""
    )

    return jsonify(
        revenue=headline["revenue"],
        orders=headline["orders"],
        customers=customers,
        products=catalogue["products"],
        low_stock=catalogue["low_stock"],
        top_products=top_products,
        revenue_by_day=revenue_by_day,
        sales_by_category=sales_by_category,
    ), 200
