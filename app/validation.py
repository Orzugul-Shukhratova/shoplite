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
