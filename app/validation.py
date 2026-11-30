"""Server-side input validation.

The server never trusts client input: the frontend mirrors these rules for
a better user experience, but every request is re-validated here before it
touches the database (brief requirement: server-side validation).
"""
import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

NAME_MAX = 100
EMAIL_MAX = 255
PASSWORD_MAX = 128
PASSWORD_MIN = 8


def validate_registration(data: dict) -> dict:
    """Return a {field: message} dict; empty dict means the payload is valid."""
    errors: dict[str, str] = {}

    name = str(data.get("name") or "").strip()
    if not name:
        errors["name"] = "Name is required."
    elif len(name) < 2:
        errors["name"] = "Name must be at least 2 characters."
    elif len(name) > NAME_MAX:
        errors["name"] = f"Name must be at most {NAME_MAX} characters."

    email = str(data.get("email") or "").strip().lower()
    if not email:
        errors["email"] = "Email is required."
    elif len(email) > EMAIL_MAX:
        errors["email"] = f"Email must be at most {EMAIL_MAX} characters."
    elif not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."

    password = str(data.get("password") or "")
    if not password:
        errors["password"] = "Password is required."
    elif len(password) < PASSWORD_MIN:
        errors["password"] = f"Password must be at least {PASSWORD_MIN} characters."
    elif len(password) > PASSWORD_MAX:
        errors["password"] = f"Password must be at most {PASSWORD_MAX} characters."
    elif not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        errors["password"] = "Password must contain at least one letter and one digit."

    return errors


# --- catalogue and checkout validation -------------------------------------


def _to_number(value):
    """Accept int/float/numeric string; return float or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def validate_product(data: dict, partial: bool = False) -> dict:
    """Validate product payloads.

    partial=True validates only the fields actually present (PATCH-style
    updates); partial=False requires the complete payload (creation).
    """
    errors: dict[str, str] = {}

    if "name" in data or not partial:
        name = str(data.get("name") or "").strip()
        if not name:
            errors["name"] = "Name is required."
        elif len(name) < 2 or len(name) > 150:
            errors["name"] = "Name must be 2-150 characters."

    if "category_id" in data or not partial:
        category_id = data.get("category_id")
        if not isinstance(category_id, int) or isinstance(category_id, bool) or category_id < 1:
            errors["category_id"] = "category_id must be a positive integer."

    if "price" in data or not partial:
        price = _to_number(data.get("price"))
        if price is None or price <= 0 or price > 9_999_999:
            errors["price"] = "Price must be a positive number."

    if "stock" in data or not partial:
        stock = data.get("stock")
        if not isinstance(stock, int) or isinstance(stock, bool) or stock < 0:
            errors["stock"] = "Stock must be a non-negative integer."

    if "description" in data:
        description = data.get("description")
        if description is not None and (not isinstance(description, str) or len(description) > 2000):
            errors["description"] = "Description must be text of at most 2000 characters."

    if "image_url" in data:
        image_url = data.get("image_url")
        if image_url is not None and (not isinstance(image_url, str) or len(image_url) > 500):
            errors["image_url"] = "image_url must be text of at most 500 characters."

    if "is_active" in data and not isinstance(data.get("is_active"), bool):
        errors["is_active"] = "is_active must be true or false."

    return errors


def validate_checkout(data: dict) -> dict:
    """Validate the checkout payload (shipping address)."""
    errors: dict[str, str] = {}

    address = str(data.get("shipping_address") or "").strip()
    if not address:
        errors["shipping_address"] = "Shipping address is required."
    elif len(address) < 10:
        errors["shipping_address"] = "Shipping address must be at least 10 characters."
    elif len(address) > 255:
        errors["shipping_address"] = "Shipping address must be at most 255 characters."

    return errors
