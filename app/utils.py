"""Small helpers: money formatting and safe redirects."""
from decimal import Decimal
from urllib.parse import urljoin, urlparse

from flask import current_app, request

# Currencies Stripe treats as having no minor unit (amount is in whole units).
ZERO_DECIMAL = {"bif", "clp", "djf", "gnf", "jpy", "kmf", "krw", "mga", "pyg",
                "rwf", "ugx", "vnd", "vuv", "xaf", "xof", "xpf"}
SYMBOLS = {"inr": "₹", "usd": "$", "eur": "€", "gbp": "£", "jpy": "¥"}


def format_money(minor_units, currency=None):
    """Turn an integer in minor units (paise/cents) into text like '₹1,299.00'."""
    currency = (currency or current_app.config["CURRENCY"]).lower()
    exponent = 0 if currency in ZERO_DECIMAL else 2
    # Decimal is used ONLY to display the number; stored money stays an int.
    value = Decimal(int(minor_units)) / (Decimal(10) ** exponent)
    symbol = SYMBOLS.get(currency)
    prefix = symbol if symbol else currency.upper() + " "
    return f"{prefix}{value:,.{exponent}f}"


def is_safe_url(target):
    """True only for relative URLs on this site (blocks open redirects)."""
    if not target or not target.startswith("/") or target.startswith(("//", "/\\")):
        return False
    host_url = urlparse(request.host_url)
    absolute = urlparse(urljoin(request.host_url, target))
    return absolute.scheme in ("http", "https") and absolute.netloc == host_url.netloc


def safe_next(default_endpoint_url):
    """Read ?next= / form 'next' and return it only if it is safe."""
    target = request.values.get("next", "")
    return target if is_safe_url(target) else default_endpoint_url
