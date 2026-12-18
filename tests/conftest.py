"""Shared test fixtures. No test ever talks to the network."""
import hashlib
import hmac
import json
import time

import pytest
import stripe

from app import create_app
from app.extensions import db
from app.models import Product
from app.seed_data import seed_database
from app.services.stripe_service import CheckoutSessionResult

WEBHOOK_SECRET = "whsec_test_dummy"


@pytest.fixture(autouse=True)
def block_stripe_network(monkeypatch):
    """Safety net: any real Stripe API call fails the test immediately."""
    def boom(*args, **kwargs):
        raise AssertionError("Test tried to call the real Stripe API")
    monkeypatch.setattr(stripe.checkout.Session, "create", boom)


@pytest.fixture
def app():
    app = create_app("config.TestConfig")
    with app.app_context():
        seed_database()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def mock_stripe(monkeypatch):
    """Replace session creation with a fake that returns a fixed session."""
    from app.services import stripe_service

    def fake(order):
        return CheckoutSessionResult(id=f"cs_test_{order.id}", url="https://checkout.stripe.com/c/pay/fake")
    monkeypatch.setattr(stripe_service, "create_checkout_session", fake)


def product(slug):
    return db.session.execute(db.select(Product).filter_by(slug=slug)).scalar_one()


def register(client, email="a@example.com", password="Passw0rd!", name="Alex"):
    return client.post("/register", data={
        "name": name, "email": email, "password": password, "confirm_password": password,
    }, follow_redirects=False)


def login(client, email="a@example.com", password="Passw0rd!"):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=False)


def add_to_cart(client, slug, quantity=1):
    return client.post("/cart/add", data={"product_id": product(slug).id, "quantity": quantity})


def sign_payload(payload: bytes, secret=WEBHOOK_SECRET, timestamp=None):
    """Build a Stripe-Signature header exactly like Stripe does."""
    timestamp = timestamp or int(time.time())
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def completed_event(order, event_id="evt_1", event_type="checkout.session.completed", **overrides):
    obj = {
        "id": order.stripe_session_id, "object": "checkout.session",
        "client_reference_id": str(order.id),
        "metadata": {"order_id": str(order.id), "order_number": order.order_number},
        "currency": order.currency, "amount_total": order.total_minor, "payment_status": "paid",
    }
    obj.update(overrides)
    return {"id": event_id, "object": "event", "type": event_type, "data": {"object": obj}}


def post_webhook(client, event, secret=WEBHOOK_SECRET, signature=None):
    payload = json.dumps(event).encode()
    header = signature if signature is not None else sign_payload(payload, secret)
    return client.post("/webhooks/stripe", data=payload, content_type="application/json",
                       headers={"Stripe-Signature": header})
