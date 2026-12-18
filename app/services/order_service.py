"""Order creation and payment confirmation.

Key rules (see README):
* Totals are computed here from database prices, never from the browser.
* An order starts as "pending". Only a verified Stripe webhook can make it "paid".
* Stock is deducted exactly once, when the order first becomes paid.
* Every Stripe event ID is stored, so repeated webhooks do nothing.
"""
import logging
import secrets
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    FULFIL_AWAITING, FULFIL_CANCELLED, FULFIL_PROCESSING, PAYMENT_EXPIRED,
    PAYMENT_FAILED, PAYMENT_PAID, PAYMENT_PENDING,
    CartItem, Order, OrderItem, Product, StripeEvent,
)

log = logging.getLogger(__name__)

# No 0/O/1/I so order numbers are easy to read out loud.
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class CheckoutError(Exception):
    """Friendly message shown to the shopper when checkout can't continue."""


def _new_order_number():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    while True:
        suffix = "".join(secrets.choice(_ALPHABET) for _ in range(6))
        number = f"SS-{stamp}-{suffix}"
        if not db.session.execute(db.select(Order.id).filter_by(order_number=number)).first():
            return number


def create_pending_order(user, lines):
    """Validate the cart against the database and create a pending Order.

    `lines` is a list of CartLine. Product rows are re-read here so that
    price, active flag and stock are the CURRENT database values.
    """
    if not lines:
        raise CheckoutError("Your cart is empty.")

    currency = current_app.config["CURRENCY"]
    order = Order(
        order_number=_new_order_number(),
        user_id=user.id,
        currency=currency,
        subtotal_minor=0,
        total_minor=0,
        payment_status=PAYMENT_PENDING,
        fulfilment_status=FULFIL_AWAITING,
    )
    subtotal = 0
    try:
        for line in lines:
            product = db.session.get(Product, line.product.id)
            if product is None or not product.is_active:
                raise CheckoutError("An item in your cart is no longer available. Please review your cart.")
            if line.quantity < 1 or line.quantity > product.stock_quantity:
                raise CheckoutError(
                    f"Not enough stock for {product.name}. Please update your cart."
                )
            if product.currency.lower() != currency.lower():
                raise CheckoutError(f"{product.name} is not priced in {currency.upper()}.")
            line_total = product.price_minor * line.quantity  # integer maths only
            subtotal += line_total
            order.items.append(OrderItem(
                product_id=product.id,
                product_name_snapshot=product.name,
                unit_price_minor=product.price_minor,
                quantity=line.quantity,
                line_total_minor=line_total,
            ))
        order.subtotal_minor = subtotal
        order.total_minor = subtotal  # no shipping/tax in this assignment
        db.session.add(order)
        db.session.commit()
    except CheckoutError:
        db.session.rollback()
        raise
    return order


def get_user_order(user, order_number):
    """Return the order only if it belongs to `user`, otherwise None."""
    return db.session.execute(
        db.select(Order).filter_by(order_number=order_number, user_id=user.id)
    ).scalar_one_or_none()


# --------------------------------------------------------------- webhooks
def _deduct_stock_and_clear_cart(order):
    """Called once, inside the transaction that marks the order paid."""
    shortfalls = []
    for item in order.items:
        if item.product_id is None:
            continue
        # Conditional UPDATE: only succeeds if enough stock is left.
        result = db.session.execute(
            db.update(Product)
            .where(Product.id == item.product_id, Product.stock_quantity >= item.quantity)
            .values(stock_quantity=Product.stock_quantity - item.quantity)
        )
        if result.rowcount == 0:
            shortfalls.append(item.product_name_snapshot)
            # Take whatever is left (never below zero) and flag the order.
            product = db.session.get(Product, item.product_id)
            if product is not None:
                product.stock_quantity = 0
        # Remove the purchased products from this user's cart.
        db.session.execute(
            db.delete(CartItem).where(
                CartItem.user_id == order.user_id, CartItem.product_id == item.product_id
            )
        )
    if shortfalls:
        order.review_note = (
            "Paid, but stock was insufficient for: " + ", ".join(shortfalls)
            + ". Contact the customer or refund in the Stripe dashboard."
        )
        log.warning("Order %s paid with stock shortfall", order.order_number)


def _find_order_for_session(session_obj):
    """Find our order from the Checkout Session's metadata / client_reference_id."""
    metadata = session_obj.get("metadata") or {}
    order_id = metadata.get("order_id") or session_obj.get("client_reference_id")
    try:
        return db.session.get(Order, int(order_id))
    except (TypeError, ValueError):
        return None


def _mark_paid(order, session_obj):
    """Verify the session matches the order, then mark it paid (once)."""
    problems = []
    if session_obj.get("id") != order.stripe_session_id:
        problems.append("session id mismatch")
    if (session_obj.get("currency") or "").lower() != order.currency.lower():
        problems.append("currency mismatch")
    if session_obj.get("amount_total") != order.total_minor:
        problems.append("amount mismatch")
    if session_obj.get("payment_status") != "paid":
        problems.append("payment_status is not 'paid'")
    if problems:
        log.error("Order %s NOT marked paid: %s", order.order_number, "; ".join(problems))
        return False
    if order.payment_status == PAYMENT_PAID:
        return True  # already done: do nothing (no second stock deduction)

    order.payment_status = PAYMENT_PAID
    order.fulfilment_status = FULFIL_PROCESSING
    order.paid_at = datetime.now(timezone.utc)
    _deduct_stock_and_clear_cart(order)
    return True


def handle_stripe_event(event):
    """Process a VERIFIED Stripe event (plain dict). Returns a short status string.

    Raises on unexpected errors so the route can answer 500 and Stripe retries.
    """
    event_id = event.get("id")
    event_type = event.get("type", "")
    if not event_id:
        return "ignored"

    if db.session.execute(db.select(StripeEvent.id).filter_by(stripe_event_id=event_id)).first():
        return "duplicate"

    session_obj = (event.get("data") or {}).get("object") or {}
    order = None
    try:
        if event_type in ("checkout.session.completed", "checkout.session.async_payment_succeeded",
                          "checkout.session.async_payment_failed", "checkout.session.expired"):
            order = _find_order_for_session(session_obj)
            if order is not None:
                _apply_checkout_event(order, event_type, session_obj)
        # Record the event in the SAME transaction as its effects.
        db.session.add(StripeEvent(
            stripe_event_id=event_id, event_type=event_type,
            order_id=order.id if order else None,
        ))
        db.session.commit()
    except IntegrityError:
        # Two copies of the same event arrived at once: the other one won.
        db.session.rollback()
        return "duplicate"
    except Exception:
        db.session.rollback()
        raise
    return "processed" if order else "ignored"


def _apply_checkout_event(order, event_type, session_obj):
    if event_type in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        # For delayed payment methods, "completed" arrives with payment_status
        # "unpaid"; the later async_payment_succeeded event carries "paid".
        _mark_paid(order, session_obj)
    elif event_type == "checkout.session.async_payment_failed":
        if order.payment_status == PAYMENT_PENDING:
            order.payment_status = PAYMENT_FAILED
    elif event_type == "checkout.session.expired":
        if order.payment_status == PAYMENT_PENDING:
            order.payment_status = PAYMENT_EXPIRED
            order.fulfilment_status = FULFIL_CANCELLED
