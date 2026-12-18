import stripe

from app.extensions import db
from app.models import CartItem, Order, StripeEvent
from app.services import stripe_service
from tests.conftest import (add_to_cart, completed_event, login, post_webhook, product, register,
                            sign_payload)


def make_order(client, slug="stoneware-mug", qty=2, **register_kwargs):
    """Register, fill cart, run checkout (Stripe mocked). Returns the Order."""
    register(client, **register_kwargs)
    add_to_cart(client, slug, qty)
    resp = client.post("/checkout/create-session")
    assert resp.status_code == 303
    return db.session.execute(db.select(Order).order_by(Order.id.desc())).scalars().first()


def test_empty_cart_cannot_checkout(app, client, mock_stripe):
    register(client)
    assert client.post("/checkout/create-session").status_code == 302
    assert db.session.query(Order).count() == 0
    assert client.get("/checkout/").status_code == 302


def test_missing_stripe_keys_show_setup_message(app, client):
    app.config["STRIPE_SECRET_KEY"] = ""
    register(client)
    add_to_cart(client, "stoneware-mug")
    resp = client.post("/checkout/create-session", follow_redirects=True)
    assert b"Payments are not set up yet" in resp.data
    assert db.session.query(Order).count() == 0
    assert client.get("/").status_code == 200       # storefront still fine


def test_server_side_totals_and_snapshots(app, client, mock_stripe):
    register(client)
    add_to_cart(client, "stoneware-mug", 2)          # 2 x 89900
    add_to_cart(client, "canvas-tote-bag", 1)        # 1 x 69900
    # Browser-supplied prices must be ignored entirely.
    resp = client.post("/checkout/create-session", data={"total": "1", "price": "1", "amount_total": "1"})
    assert resp.status_code == 303
    assert resp.headers["Location"].startswith("https://checkout.stripe.com/")
    order = db.session.execute(db.select(Order)).scalar_one()
    assert order.total_minor == 2 * 89900 + 69900 and order.subtotal_minor == order.total_minor
    assert order.payment_status == "pending"
    assert order.stripe_session_id == f"cs_test_{order.id}"
    assert order.order_number.startswith("SS-")
    assert sorted(i.unit_price_minor for i in order.items) == [69900, 89900]
    # Snapshot survives a later price change
    product("stoneware-mug").price_minor = 1
    db.session.commit()
    assert order.items[0].unit_price_minor in (89900, 69900)


def test_stock_rechecked_at_checkout(app, client, mock_stripe):
    register(client)
    add_to_cart(client, "brass-table-lamp", 2)
    product("brass-table-lamp").stock_quantity = 1   # sold elsewhere meanwhile
    db.session.commit()
    resp = client.post("/checkout/create-session", follow_redirects=True)
    assert b"Not enough stock" in resp.data
    assert db.session.query(Order).count() == 0


def test_stripe_session_params_come_from_database(app, client, monkeypatch):
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return {"id": "cs_test_abc", "url": "https://checkout.stripe.com/c/pay/abc"}
    monkeypatch.setattr(stripe.checkout.Session, "create", fake_create)
    register(client)
    add_to_cart(client, "stoneware-mug", 3)
    client.post("/checkout/create-session")
    order = db.session.execute(db.select(Order)).scalar_one()
    assert captured["mode"] == "payment"
    assert captured["line_items"][0]["quantity"] == 3
    assert captured["line_items"][0]["price_data"]["unit_amount"] == 89900
    assert captured["line_items"][0]["price_data"]["currency"] == "inr"
    assert captured["client_reference_id"] == str(order.id)
    assert captured["metadata"]["order_number"] == order.order_number
    assert captured["success_url"].startswith("http://localhost/checkout/success")
    assert captured["api_key"] == "sk_test_dummy"


def test_stripe_api_failure_is_handled(app, client, monkeypatch):
    def fail(**kwargs):
        raise stripe.APIConnectionError("down")
    monkeypatch.setattr(stripe.checkout.Session, "create", fail)
    register(client)
    add_to_cart(client, "stoneware-mug")
    resp = client.post("/checkout/create-session", follow_redirects=True)
    assert b"could not reach the payment provider" in resp.data
    assert db.session.execute(db.select(Order)).scalar_one().payment_status == "failed"


def test_success_redirect_does_not_mark_paid(app, client, mock_stripe):
    order = make_order(client)
    resp = client.get(f"/checkout/success?order={order.order_number}")
    assert resp.status_code == 200 and b"Waiting for payment confirmation" in resp.data
    db.session.refresh(order)
    assert order.payment_status == "pending"
    assert product("stoneware-mug").stock_quantity == 40       # no deduction
    assert db.session.query(CartItem).count() == 1             # cart not cleared


def test_users_cannot_see_other_users_orders(app, client, mock_stripe):
    order = make_order(client)
    client.post("/logout")
    register(client, email="b@example.com", name="Bea")
    assert client.get(f"/account/orders/{order.order_number}").status_code == 404
    assert client.get(f"/checkout/success?order={order.order_number}").status_code == 404
    client.post("/logout")
    login(client)
    assert client.get(f"/account/orders/{order.order_number}").status_code == 200
    assert order.order_number in client.get("/account/").get_data(as_text=True)


# ------------------------------------------------------------- webhooks
def test_webhook_rejects_bad_signature(app, client, mock_stripe):
    order = make_order(client)
    event = completed_event(order)
    assert post_webhook(client, event, signature="t=1,v1=deadbeef").status_code == 400
    assert post_webhook(client, event, secret="whsec_wrong").status_code == 400
    assert client.post("/webhooks/stripe", data=b"{}", content_type="application/json").status_code == 400
    db.session.refresh(order)
    assert order.payment_status == "pending"


def test_webhook_rejects_non_json_payload(app, client):
    payload = b"not json"
    resp = client.post("/webhooks/stripe", data=payload,
                       headers={"Stripe-Signature": sign_payload(payload)})
    assert resp.status_code == 400


def test_webhook_503_when_secret_missing(app, client):
    app.config["STRIPE_WEBHOOK_SECRET"] = ""
    assert client.post("/webhooks/stripe", data=b"{}").status_code == 503


def test_verified_webhook_marks_paid_deducts_stock_clears_cart(app, client, mock_stripe):
    order = make_order(client, qty=2)
    assert post_webhook(client, completed_event(order)).status_code == 200
    db.session.refresh(order)
    assert order.payment_status == "paid" and order.fulfilment_status == "processing"
    assert order.paid_at is not None
    assert product("stoneware-mug").stock_quantity == 38
    assert db.session.query(CartItem).count() == 0
    assert b"Payment confirmed" in client.get(f"/checkout/success?order={order.order_number}").data


def test_duplicate_events_are_idempotent(app, client, mock_stripe):
    order = make_order(client, qty=2)
    first = post_webhook(client, completed_event(order, event_id="evt_same"))
    second = post_webhook(client, completed_event(order, event_id="evt_same"))
    assert first.get_json()["status"] == "processed" and second.get_json()["status"] == "duplicate"
    # A *different* event id for the same, already-paid order must not deduct again either.
    third = post_webhook(client, completed_event(order, event_id="evt_other"))
    assert third.status_code == 200
    assert product("stoneware-mug").stock_quantity == 38
    assert db.session.query(StripeEvent).filter_by(stripe_event_id="evt_same").count() == 1


def test_mismatched_amount_currency_or_session_not_paid(app, client, mock_stripe):
    order = make_order(client)
    for i, bad in enumerate([{"amount_total": 1}, {"currency": "usd"}, {"id": "cs_other"}]):
        assert post_webhook(client, completed_event(order, event_id=f"evt_bad{i}", **bad)).status_code == 200
        db.session.refresh(order)
        assert order.payment_status == "pending"
    assert product("stoneware-mug").stock_quantity == 40


def test_unpaid_completed_session_waits_for_async_success(app, client, mock_stripe):
    order = make_order(client)
    post_webhook(client, completed_event(order, event_id="evt_a", payment_status="unpaid"))
    db.session.refresh(order)
    assert order.payment_status == "pending"
    post_webhook(client, completed_event(order, event_id="evt_b",
                                         event_type="checkout.session.async_payment_succeeded"))
    db.session.refresh(order)
    assert order.payment_status == "paid"


def test_async_payment_failure(app, client, mock_stripe):
    order = make_order(client)
    post_webhook(client, completed_event(order, event_id="evt_f",
                                         event_type="checkout.session.async_payment_failed",
                                         payment_status="unpaid"))
    db.session.refresh(order)
    assert order.payment_status == "failed"


def test_expired_session_marks_pending_order_expired(app, client, mock_stripe):
    order = make_order(client)
    post_webhook(client, completed_event(order, event_id="evt_x", event_type="checkout.session.expired",
                                         payment_status="unpaid"))
    db.session.refresh(order)
    assert order.payment_status == "expired" and order.fulfilment_status == "cancelled"


def test_stock_shortfall_is_flagged_not_negative(app, client, mock_stripe):
    order = make_order(client, slug="brass-table-lamp", qty=2)
    product("brass-table-lamp").stock_quantity = 1     # sold elsewhere before payment arrived
    db.session.commit()
    post_webhook(client, completed_event(order))
    db.session.refresh(order)
    assert order.payment_status == "paid"
    assert "insufficient" in order.review_note
    assert product("brass-table-lamp").stock_quantity == 0


def test_unknown_event_types_are_acknowledged(app, client):
    event = {"id": "evt_misc", "type": "customer.created", "data": {"object": {}}}
    assert post_webhook(client, event).status_code == 200


def test_webhook_signature_is_checked_by_real_sdk(app):
    """Direct check of the verification helper (no HTTP)."""
    import json
    payload = json.dumps({"id": "evt_1", "type": "x"}).encode()
    with app.app_context():
        assert stripe_service.construct_event(payload, sign_payload(payload))["id"] == "evt_1"
