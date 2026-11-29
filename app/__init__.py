"""ShopLite - a lightweight e-commerce store prototype (UDE5007CM capstone).

Application factory: every part of the app (blueprints, middleware, error
handlers) is registered against the Flask app created here, so tests can
build isolated instances with create_app().
"""
from flask import Flask, jsonify
from flask_jwt_extended import JWTManager

from . import db
from .auth import bp as auth_bp
from .config import get_config


def create_app(config_name=None):
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_name or get_config())

    # Wire the PostgreSQL connection pool when a database URL is configured.
    if app.config.get("DATABASE_URL"):
        db.init_pool(app.config["DATABASE_URL"])

    jwt = JWTManager(app)

    app.register_blueprint(auth_bp)

    @app.get("/api/health")
    def health():
        """Liveness probe: reports app status and database reachability."""
        payload = {"status": "ok"}
        try:
            payload["database"] = "ok" if db.check() else "error"
        except RuntimeError as exc:
            payload["database"] = f"unconfigured: {exc}"
        except Exception as exc:  # pool/timeout/connection errors
            payload["status"] = "degraded"
            payload["database"] = f"error: {type(exc).__name__}"
        return jsonify(payload), 200 if payload["status"] == "ok" else 503

    return app
