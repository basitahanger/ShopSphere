"""All Stripe-specific code lives here (routes stay thin).

We use Stripe-hosted Checkout: card details never touch this server.
"""
import json
import logging
from dataclasses import dataclass

import stripe
from flask import current_app

log = logging.getLogger(__name__)


class StripeNotConfigured(Exception):
    """Stripe keys are missing."""


class StripeCheckoutError(Exception):
    """Stripe rejected the request or could not be reached."""


@dataclass
class CheckoutSessionResult:
    id: str
    url: str


def is_configured():
    return bool(current_app.config.get("STRIPE_SECRET_KEY"))


def webhook_configured():
    return bool(current_app.config.get("STRIPE_WEBHOOK_SECRET"))


def is_test_mode():
    """True when the secret key is a TEST key (starts with sk_test_ / rk_test_)."""
    key = current_app.config.get("STRIPE_SECRET_KEY", "")
    return key.startswith(("sk_test_", "rk_test_"))


def create_checkout_session(order):
    """Create a Stripe Checkout Session for an existing pending order.

    Line items come from the OrderItem snapshots (database values),
    never from anything the browser sent.
    """
    if not is_configured():
        raise StripeNotConfigured("Stripe is not configured.")

    base_url = current_app.config["BASE_URL"]
    line_items = [
        {
            "quantity": item.quantity,
            "price_data": {
                "currency": order.currency.lower(),
                "unit_amount": item.unit_price_minor,  # integer minor units
                "product_data": {"name": item.product_name_snapshot},
            },
        }
        for item in order.items
    ]
    try:
        session = stripe.checkout.Session.create(
            api_key=current_app.config["STRIPE_SECRET_KEY"],
            mode="payment",
            line_items=line_items,
            success_url=f"{base_url}/checkout/success?order={order.order_number}",
            cancel_url=f"{base_url}/checkout/cancel?order={order.order_number}",
            client_reference_id=str(order.id),
            metadata={"order_id": str(order.id), "order_number": order.order_number},
            customer_email=order.user.email,
        )
    except stripe.StripeError as exc:
        # Log the type only: error text can contain request details.
        log.error("Stripe session creation failed: %s", type(exc).__name__)
        raise StripeCheckoutError("We could not reach the payment provider. Please try again.") from exc
    return CheckoutSessionResult(id=session["id"], url=session["url"])


def construct_event(payload, signature_header):
    """Verify the webhook signature and return the event as a plain dict.

    Raises ValueError (bad payload) or stripe.SignatureVerificationError.
    """
    secret = current_app.config.get("STRIPE_WEBHOOK_SECRET")
    if not secret:
        raise StripeNotConfigured("Webhook secret is not configured.")
    # construct_event checks the HMAC signature and the timestamp tolerance.
    stripe.Webhook.construct_event(payload, signature_header, secret)
    return json.loads(payload)
