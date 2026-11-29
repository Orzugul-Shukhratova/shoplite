"""ShopLite - a lightweight e-commerce store prototype (UDE5007CM capstone).

Application factory: every part of the app (blueprints, middleware, error
handlers) is registered against the Flask app created here, so tests can
build isolated instances with create_app().
"""
from flask import Flask, jsonify

from .config import get_config


def create_app(config_name=None):
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_name or get_config())

    @app.get("/api/health")
    def health():
        """Liveness probe used by deployment platform checks."""
        return jsonify(status="ok"), 200

    return app
