"""Products API: public catalogue browsing plus admin-only management.

Query building notes: WHERE clauses are assembled from fixed SQL fragments
only - every user-supplied value travels as a %s parameter, and sort orders
come from a whitelist dict, so neither injection vector exists.
"""
import math

from flask import Blueprint, jsonify, request
from flask_jwt_extended import verify_jwt_in_request
from psycopg.errors import RestrictViolation, UniqueViolation

from . import db
from .guards import admin_required
from .validation import validate_product

bp = Blueprint("products", __name__, url_prefix="/api/products")
categories_bp = Blueprint("categories", __name__, url_prefix="/api/categories")

# Joined product row used by every read, so API and page responses match.
PRODUCT_SELECT = """
    SELECT p.id, p.category_id, c.name AS category_name, p.name, p.description,
           p.price, p.stock, p.image_url, p.is_active, p.created_at
    FROM products p
    JOIN categories c ON c.id = p.category_id
"""

# Sort orders are chosen from this whitelist, never from user input.
_SORTS = {
    "newest": "p.created_at DESC, p.id DESC",
    "price_asc": "p.price ASC, p.id ASC",
    "price_desc": "p.price DESC, p.id ASC",
    "name": "p.name ASC",
}

_EDITABLE = ("category_id", "name", "description", "price", "stock", "image_url", "is_active")


def _pagination():
    """Parse page/per_page query parameters with sane bounds."""
    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(50, max(1, int(request.args.get("per_page", 12))))
    except ValueError:
        return None
    return page, per_page


@categories_bp.get("")
def list_categories():
    """Public list of categories, used for filter menus."""
    categories = db.fetch_all(
        """SELECT c.id, c.name, COUNT(p.id) AS products
           FROM categories c
           LEFT JOIN products p ON p.category_id = c.id AND p.is_active
           GROUP BY c.id
           ORDER BY c.name"""
    )
    return jsonify(categories=categories), 200


@bp.get("")
def list_products():
    """Browse the catalogue: search, category filter, price range, sorting."""
    result = verify_jwt_in_request(optional=True)
    # flask-jwt-extended 4.x returns (header, claims) when a token is
    # supplied and None when it is not.
    claims = result[1] if result else {}
    is_admin = claims.get("role") == "admin"

    conditions, params = [], []

    # Only admins may list deactivated products.
    if not (is_admin and request.args.get("include_inactive") == "true"):
        conditions.append("p.is_active")

    q = (request.args.get("q") or "").strip()
    if q:
        conditions.append("(p.name ILIKE %s OR p.description ILIKE %s)")
        params.extend([f"%{q}%", f"%{q}%"])

    category = (request.args.get("category") or "").strip()
    if category:
        conditions.append("c.name ILIKE %s")
        params.append(category)

    for arg, operator in (("min_price", ">="), ("max_price", "<=")):
        value = (request.args.get(arg) or "").strip()
        if value:
            number = validate_product({"price": value})
            if "price" in number:
                return jsonify(message=f"{arg} must be a number."), 400
            conditions.append(f"p.price {operator} %s")
            params.append(float(value))

    sort = _SORTS.get(request.args.get("sort", ""), _SORTS["newest"])

    pages = _pagination()
    if pages is None:
        return jsonify(message="page and per_page must be integers."), 400
    page, per_page = pages

    # The admin list-all case produces no conditions, so no WHERE clause.
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    total = db.fetch_one(
        "SELECT COUNT(*) AS n FROM products p JOIN categories c ON c.id = p.category_id" + where,
        tuple(params),
    )["n"]

    products = db.fetch_all(
        PRODUCT_SELECT + where + f" ORDER BY {sort} LIMIT %s OFFSET %s",
        (*params, per_page, (page - 1) * per_page),
    )

    return jsonify(
        products=products,
        page=page,
        per_page=per_page,
        total=total,
        total_pages=max(1, math.ceil(total / per_page)),
    ), 200


@bp.get("/<int:product_id>")
def get_product(product_id):
    product = db.fetch_one(PRODUCT_SELECT + " WHERE p.id = %s", (product_id,))
    if product is None:
        return jsonify(message="Product not found."), 404
    return jsonify(product=product), 200


@bp.post("")
@admin_required
def create_product():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(message="Expected a JSON body."), 400

    errors = validate_product(data)
    if errors:
        return jsonify(message="Validation failed.", errors=errors), 400

    category = db.fetch_one("SELECT id FROM categories WHERE id = %s", (data["category_id"],))
    if category is None:
        return jsonify(
            message="Validation failed.",
            errors={"category_id": "Category does not exist."},
        ), 400

    try:
        row = db.insert_returning(
            """INSERT INTO products (category_id, name, description, price, stock, image_url)
               VALUES (%s, %s, %s, %s, %s, %s)
               RETURNING id""",
            (
                data["category_id"],
                str(data["name"]).strip(),
                data.get("description"),
                data["price"],
                data.get("stock", 0),
                data.get("image_url"),
            ),
        )
    except UniqueViolation:
        return jsonify(
            message="Validation failed.",
            errors={"name": "A product with this name already exists."},
        ), 409

    product = db.fetch_one(PRODUCT_SELECT + " WHERE p.id = %s", (row["id"],))
    return jsonify(message="Product created.", product=product), 201


@bp.put("/<int:product_id>")
@admin_required
def update_product(product_id):
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(message="Expected a JSON body."), 400

    errors = validate_product(data, partial=True)
    if errors:
        return jsonify(message="Validation failed.", errors=errors), 400

    fields = {key: data[key] for key in _EDITABLE if key in data}
    if not fields:
        return jsonify(message="No editable fields supplied."), 400

    if "category_id" in fields:
        category = db.fetch_one("SELECT id FROM categories WHERE id = %s", (fields["category_id"],))
        if category is None:
            return jsonify(
                message="Validation failed.",
                errors={"category_id": "Category does not exist."},
            ), 400

    # Field names come from the _EDITABLE whitelist, values from parameters.
    set_clause = ", ".join(f"{key} = %s" for key in fields)
    try:
        updated = db.execute(
            f"UPDATE products SET {set_clause} WHERE id = %s",
            (*fields.values(), product_id),
        )
    except UniqueViolation:
        return jsonify(
            message="Validation failed.",
            errors={"name": "A product with this name already exists."},
        ), 409

    if updated == 0:
        return jsonify(message="Product not found."), 404

    product = db.fetch_one(PRODUCT_SELECT + " WHERE p.id = %s", (product_id,))
    return jsonify(message="Product updated.", product=product), 200


@bp.delete("/<int:product_id>")
@admin_required
def delete_product(product_id):
    try:
        deleted = db.execute("DELETE FROM products WHERE id = %s", (product_id,))
    except RestrictViolation:
        # order_items references products with ON DELETE RESTRICT, which
        # Postgres reports as SQLSTATE 23001 (a distinct error class from
        # 23503 ForeignKeyViolation): a product
        # that appears in any order must stay for the record; deactivate it.
        return jsonify(
            message="Product has order history and cannot be deleted. Deactivate it instead."
        ), 409

    if deleted == 0:
        return jsonify(message="Product not found."), 404
    return jsonify(message="Product deleted."), 200
