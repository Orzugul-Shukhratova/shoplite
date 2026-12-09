"""ShopLite - a lightweight e-commerce store prototype (UDE5007CM capstone).

Application factory: every part of the app (blueprints, middleware, error
handlers) is registered against the Flask app created here, so tests can
build isolated instances with create_app().
"""
import encodings.idna  # noqa: F401  load at boot: lazy lookup inside Gunicorn threads failed on Render
import logging
from datetime import date, datetime
from decimal import Decimal

from flask import Flask, jsonify
from flask.json.provider import DefaultJSONProvider
from flask_jwt_extended import JWTManager
from werkzeug.middleware.proxy_fix import ProxyFix

from . import db
from .admin import bp as admin_bp
from .auth import bp as auth_bp
from .auth import is_token_revoked
from .cart import bp as cart_bp
from .config import get_config
from .orders import bp as orders_bp
from .pages import bp as pages_bp
from .products import bp as products_bp
from .products import categories_bp
from .security import init_security, limiter


class ApiJSONProvider(DefaultJSONProvider):
    """JSON encoding tuned for API consumers.

    Timestamps use ISO 8601 (easy to parse in JavaScript) and NUMERIC
    columns become floats at the JSON boundary - the database keeps exact
    NUMERIC values, conversion happens only for display.
    """

    @staticmethod
    def default(o):
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        if isinstance(o, Decimal):
            return float(o)
        return DefaultJSONProvider.default(o)


def create_app(config_name=None):
    """Create and configure the Flask application."""
    # Without a root handler the pool's "error connecting" warnings never reach the logs.
    logging.basicConfig(level=logging.WARNING)
    app = Flask(__name__)
    app.config.from_object(config_name or get_config())

    # Fail fast in production rather than run with guessable signing keys
    # (anyone could forge an admin JWT) or without a database.
    if not app.debug:
        for key in ("SECRET_KEY", "JWT_SECRET_KEY"):
            value = app.config.get(key) or ""
            if len(value) < 32 or value.startswith(("dev-only", "change-me")):
                raise RuntimeError(f"{key} must be set to a random string of 32+ characters in production.")
        if not app.config.get("DATABASE_URL"):
            raise RuntimeError("DATABASE_URL must be set in production.")

    # Wire the PostgreSQL connection pool when a database URL is configured.
    if app.config.get("DATABASE_URL"):
        db.init_pool(app.config["DATABASE_URL"])

    # In production the app sits behind the platform's TLS proxy: trust its
    # X-Forwarded-For/-Proto so rate limits key on the real client IP and
    # HTTPS is detected (otherwise force_https would redirect forever).
    if not app.debug:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    init_security(app)

    jwt = JWTManager(app)
    app.json = ApiJSONProvider(app)

    # Tokens recorded at sign-out are refused for every protected route.
    @jwt.token_in_blocklist_loader
    def token_revoked(jwt_header, jwt_payload):
        return is_token_revoked(jwt_payload["jti"])

    @jwt.revoked_token_loader
    def revoked_token(jwt_header, jwt_payload):
        return jsonify(message="Token has been revoked. Please log in again."), 401

    app.register_blueprint(auth_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(pages_bp)

    @app.get("/api/health")
    @limiter.exempt  # polled by the hosting platform's health checks
    def health():
        """Liveness probe: reports app status and database reachability."""
        payload = {"status": "ok"}
        try:
            payload["database"] = "ok" if db.check() else "error"
        except RuntimeError as exc:
            payload["database"] = f"unconfigured: {exc}"
        except Exception as exc:  # pool/timeout/connection errors
            app.logger.exception("database health check failed")  # full cause goes to the logs only
            # TEMPORARY DIAGNOSTIC: one direct connection, to see the real network/auth error.
            try:
                import psycopg
                psycopg.connect(app.config["DATABASE_URL"], connect_timeout=8).close()
                app.logger.error("DIAG direct connect OK")
            except Exception as diag:
                app.logger.error("DIAG direct connect failed: %s: %s", type(diag).__name__, diag)
            payload["status"] = "degraded"
            payload["database"] = f"error: {type(exc).__name__}"
        return jsonify(payload), 200 if payload["status"] == "ok" else 503

    return app
