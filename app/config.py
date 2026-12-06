"""Application configuration loaded from environment variables.

Secrets never live in the code base: they come from .env locally and from
the platform dashboard in production (see .env.example for the required keys).
"""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base configuration shared by every environment."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-not-for-production")
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-only-not-for-production")

    # JWT lifetimes: short-lived access tokens limit the blast radius of a
    # leaked token; the refresh token lets clients renew without re-login.
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=7)

    # PostgreSQL connection string (Neon in dev and production).
    DATABASE_URL = os.environ.get("DATABASE_URL", "")

    # Reject request bodies larger than 1 MB (roadmap: request size limits).
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024

    # Rate-limit counters (Flask-Limiter). memory:// suits one process; use a
    # Redis URL when several workers must share the counts.
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True  # X-RateLimit-* headers show clients their budget


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
}


def get_config():
    """Pick a config class from FLASK_ENV (defaults to development)."""
    return config_by_name[os.environ.get("FLASK_ENV", "development")]
