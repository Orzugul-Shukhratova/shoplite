"""Page routes: the Jinja2 templates behind the web interface.

Division of labour (report section 5): Flask renders the page shell and
anything needed for the first paint - navigation, filter form, the product
detail - with Jinja2. Lists that the visitor can filter or change (catalogue
grid, cart, orders, admin tables) are fetched from the REST API by
JavaScript so the page updates without a full reload.

Templates themselves hold no private data: every protected value is
delivered by the API only after the JWT is checked.
"""
from flask import Blueprint, abort, render_template, request

from . import db
from .products import PRODUCT_SELECT

bp = Blueprint("pages", __name__)


def _categories():
    return db.fetch_all("SELECT id, name FROM categories ORDER BY name")


@bp.get("/")
def catalogue():
    """Storefront: shell plus a server-rendered filter form."""
    return render_template(
        "index.html",
        categories=_categories(),
        active_category=request.args.get("category", ""),
    )


@bp.get("/products/<int:product_id>")
def product_detail(product_id):
    """Full server-rendered product page; sold-out items stay visible."""
    product = db.fetch_one(
        PRODUCT_SELECT + " WHERE p.id = %s AND p.is_active", (product_id,)
    )
    if product is None:
        abort(404)
    return render_template("product_detail.html", product=product)
