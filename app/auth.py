"""Authentication API: register, login, token refresh, current user.

Security decisions (report sections 3/5 and viva):
  * Passwords are hashed with Werkzeug's scrypt via generate_password_hash;
    plain-text passwords are never stored or logged.
  * JWT bearer tokens (Flask-JWT-Extended): a 15-minute access token plus a
    7-day refresh token. Header-based tokens avoid the CSRF exposure that
    browser cookies carry, at the cost of client-side storage - a trade-off
    we justify in the report.
  * Login failures return one generic message so attackers cannot learn
    whether the email or the password was wrong (user enumeration defence).
"""
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
)
from psycopg.errors import UniqueViolation
from werkzeug.security import check_password_hash, generate_password_hash

from . import db
from .security import limiter
from .validation import validate_registration

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

USER_COLUMNS = "id, name, email, role, created_at"


def is_token_revoked(token_id: str) -> bool:
    """Blocklist lookup, called by flask-jwt-extended for every request."""
    row = db.fetch_one("SELECT 1 FROM revoked_tokens WHERE token_id = %s", (token_id,))
    return row is not None


def _tokens_for(user: dict) -> dict:
    """Issue an access/refresh token pair for a user."""
    claims = {"role": user["role"], "email": user["email"]}
    return {
        "access_token": create_access_token(
            identity=str(user["id"]), additional_claims=claims
        ),
        "refresh_token": create_refresh_token(
            identity=str(user["id"]), additional_claims=claims
        ),
    }


@bp.post("/register")
@limiter.limit("10 per hour")
def register():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(message="Expected a JSON body."), 400

    errors = validate_registration(data)
    if errors:
        return jsonify(message="Validation failed.", errors=errors), 400

    email = str(data["email"]).strip().lower()
    try:
        user = db.insert_returning(
            f"""INSERT INTO users (name, email, password_hash, role)
                VALUES (%s, %s, %s, 'customer')
                RETURNING {USER_COLUMNS}""",
            (str(data["name"]).strip(), email, generate_password_hash(data["password"])),
        )
    except UniqueViolation:
        # The database UNIQUE constraint is the race-proof backstop behind
        # the pre-check; either way the response is the same.
        return jsonify(message="Validation failed.", errors={"email": "This email is already registered."}), 409

    return jsonify(user=user, **_tokens_for(user)), 201


@bp.post("/login")
@limiter.limit("5 per minute; 30 per hour")
def login():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(message="Expected a JSON body."), 400

    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")

    user = db.fetch_one(
        "SELECT id, name, email, role, password_hash FROM users WHERE email = %s",
        (email,),
    )
    if user is None or not check_password_hash(user["password_hash"], password):
        # Same message for unknown email and wrong password on purpose.
        return jsonify(message="Invalid email or password."), 401

    user.pop("password_hash")
    return jsonify(user=user, **_tokens_for(user)), 200


@bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    """Exchange a valid refresh token for a fresh access token."""
    claims = get_jwt()
    return jsonify(access_token=create_access_token(identity=get_jwt_identity(), additional_claims={
        "role": claims.get("role"),
        "email": claims.get("email"),
    })), 200


@bp.post("/logout")
@jwt_required(refresh=True)
def logout():
    """Sign out: revoke the refresh token so it can never mint new tokens.

    The short-lived access token dies on its own within 15 minutes; without
    this step the refresh token would stay usable for seven days.
    """
    claims = get_jwt()
    expires = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
    db.execute(
        """INSERT INTO revoked_tokens (token_id, expires_at)
           VALUES (%s, %s) ON CONFLICT (token_id) DO NOTHING""",
        (claims["jti"], expires),
    )
    # Housekeeping: entries past their expiry can no longer match anything.
    db.execute("DELETE FROM revoked_tokens WHERE expires_at < now()")
    return jsonify(message="Signed out."), 200


@bp.get("/me")
@jwt_required()
def me():
    user = db.fetch_one(
        f"SELECT {USER_COLUMNS} FROM users WHERE id = %s", (get_jwt_identity(),)
    )
    if user is None:
        return jsonify(message="User no longer exists."), 404
    return jsonify(user=user), 200
