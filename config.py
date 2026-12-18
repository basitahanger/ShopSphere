"""Application configuration.

Every secret is read from environment variables (a local ".env" file is
loaded by run.py / create_app). Nothing sensitive is hardcoded here.
"""
import logging
import os
import secrets

from dotenv import load_dotenv

load_dotenv()  # reads .env if it exists; does nothing otherwise

log = logging.getLogger(__name__)


def _bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


class Config:
    ENV_NAME = os.environ.get("FLASK_ENV", "development").lower()
    IS_PRODUCTION = ENV_NAME == "production"

    # --- Secret key -------------------------------------------------------
    # If SECRET_KEY is missing in development we create a random one for this
    # run only (sessions are lost on restart). In production it is required.
    SECRET_KEY = os.environ.get("SECRET_KEY") or None
    if not SECRET_KEY:
        if IS_PRODUCTION:
            raise RuntimeError("SECRET_KEY must be set when FLASK_ENV=production")
        SECRET_KEY = secrets.token_hex(32)
        log.warning("SECRET_KEY not set: using a temporary random key for this run.")

    # --- Database ---------------------------------------------------------
    # A relative sqlite path is created inside the "instance" folder.
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///shopsphere.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # --- Stripe (all optional so the storefront still starts without them) --
    STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "").strip()
    STRIPE_PUBLISHABLE_KEY = os.environ.get("STRIPE_PUBLISHABLE_KEY", "").strip()
    STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()
    CURRENCY = os.environ.get("STRIPE_CURRENCY", "inr").strip().lower() or "inr"
    BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:5000").rstrip("/")

    # --- Shop behaviour ---------------------------------------------------
    MAX_QTY_PER_LINE = 10
    PRODUCTS_PER_PAGE = 8
    SEED_ON_STARTUP = True

    # --- Cookies / sessions ----------------------------------------------
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Secure cookies need HTTPS, so only force them in production.
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", IS_PRODUCTION)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE


class TestConfig(Config):
    """Used by the automated tests: in-memory DB, fake Stripe keys, no network."""
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    SEED_ON_STARTUP = False
    STRIPE_SECRET_KEY = "sk_test_dummy"
    STRIPE_PUBLISHABLE_KEY = "pk_test_dummy"
    STRIPE_WEBHOOK_SECRET = "whsec_test_dummy"
    CURRENCY = "inr"
    BASE_URL = "http://localhost"
    SESSION_COOKIE_SECURE = False
