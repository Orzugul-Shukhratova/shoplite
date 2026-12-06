"""HTTP hardening: security headers (Flask-Talisman) and rate limiting
(Flask-Limiter).

Content-Security-Policy: scripts load only from this origin or carry the
per-request nonce Jinja adds to each inline <script>, so injected markup
cannot run code. Styles allow 'unsafe-inline' because Bootstrap components,
Chart.js and a few templates set style attributes; style injection is far
less dangerous than script injection.
"""
from flask import jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_talisman import Talisman

CSP = {
    "default-src": "'self'",
    "script-src": "'self'",
    "style-src": ["'self'", "'unsafe-inline'"],
    # https: lets admins point product images at an external host.
    "img-src": ["'self'", "data:", "https:"],
    "font-src": "'self'",
    "connect-src": "'self'",
    "object-src": "'none'",
    "base-uri": "'self'",
    "form-action": "'self'",
    "frame-ancestors": "'none'",
}

# shortcut: in-memory counters are per worker process, so with N Gunicorn
# workers a client gets up to N x the limit; set RATELIMIT_STORAGE_URI to a
# Redis URL when running more than one worker.
limiter = Limiter(key_func=get_remote_address, default_limits=["300 per minute"])


def init_security(app):
    Talisman(
        app,
        content_security_policy=CSP,
        content_security_policy_nonce_in=["script-src"],
        # HTTPS redirects and HSTS only where TLS exists (the hosting platform).
        force_https=not app.debug,
        strict_transport_security=not app.debug,
        frame_options="DENY",
        session_cookie_secure=not app.debug,
    )
    limiter.init_app(app)

    @app.errorhandler(429)
    def too_many_requests(err):
        return jsonify(message=f"Too many requests ({err.description}). Please wait and try again."), 429
