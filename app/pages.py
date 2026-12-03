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
from .admin import ALLOWED_TRANSITIONS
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


def _safe_next(target: str | None) -> str:
    """Only allow a redirect to a path on this site (blocks open redirects)."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return "/"


@bp.get("/login")
def login():
    return render_template("login.html", next_url=_safe_next(request.args.get("next")))


@bp.get("/register")
def register():
    return render_template("register.html")


@bp.get("/account")
def account():
    return render_template("account.html")


# Cart, checkout and order pages are public shells: the API refuses to fill
# them for anyone without a valid token, and the page script redirects to
# the login page when there is no session.
@bp.get("/cart")
def cart():
    return render_template("cart.html")


@bp.get("/checkout")
def checkout():
    return render_template("checkout.html")


@bp.get("/orders")
def orders():
    return render_template("orders.html")


@bp.get("/orders/<int:order_id>")
def order_detail(order_id):
    return render_template("order_detail.html")


# Admin pages are shells too: every admin API call is refused with 403
# unless the JWT carries the admin role, so the shell itself exposes nothing.
@bp.get("/admin")
def admin_dashboard():
    return render_template("admin/dashboard.html")


@bp.get("/admin/products")
def admin_products():
    return render_template("admin/products.html", categories=_categories())


@bp.get("/admin/orders")
def admin_orders():
    # The page offers only the moves the API will accept (single source of truth).
    transitions = {status: sorted(nxt) for status, nxt in ALLOWED_TRANSITIONS.items()}
    return render_template("admin/orders.html", transitions=transitions)
