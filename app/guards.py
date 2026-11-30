"""Route guards: authorisation decorators shared by the blueprints.

Authentication (who you are) happens through flask-jwt-extended; these
guards add authorisation (what you may do) on top, using the role claim
written into every token at login time.
"""
from functools import wraps

from flask import jsonify
from flask_jwt_extended import get_jwt, verify_jwt_in_request


def admin_required(fn):
    """Allow the route only for JWTs carrying the admin role claim."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        if get_jwt().get("role") != "admin":
            return jsonify(message="Admin privileges required."), 403
        return fn(*args, **kwargs)

    return wrapper
