import logging

import stripe
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import csrf, db
from app.services import cart_service, order_service, stripe_service
from app.services.order_service import CheckoutError
from app.services.stripe_service import StripeCheckoutError

log = logging.getLogger(__name__)

bp = Blueprint("checkout", __name__, url_prefix="/checkout")
webhook_bp = Blueprint("webhooks", __name__, url_prefix="/webhooks")


@bp.route("/")
@login_required
def review():
    lines = cart_service.get_lines(current_user)
    if not lines:
        flash("Your cart is empty.", "info")
        return redirect(url_for("cart.view"))
    return render_template(
        "checkout/review.html", lines=lines, subtotal=cart_service.subtotal_minor(lines),
        stripe_ready=stripe_service.is_configured(), test_mode=stripe_service.is_test_mode(),
    )


@bp.route("/create-session", methods=["POST"])
@login_required
def create_session():
    lines = cart_service.get_lines(current_user)
    if not lines:
        flash("Your cart is empty.", "info")
        return redirect(url_for("cart.view"))
    if not stripe_service.is_configured():
        flash("Payments are not set up yet: the site owner needs to add Stripe keys (see README).", "error")
        return redirect(url_for("checkout.review"))

    try:
        order = order_service.create_pending_order(current_user, lines)
    except CheckoutError as exc:
        flash(str(exc), "error")
        return redirect(url_for("cart.view"))

    try:
        result = stripe_service.create_checkout_session(order)
    except StripeCheckoutError as exc:
        order.payment_status = "failed"
        db.session.commit()
        flash(str(exc), "error")
        return redirect(url_for("checkout.review"))

    order.stripe_session_id = result.id
    db.session.commit()
    # 303 = "now GET the next page", the standard redirect after a POST.
    return redirect(result.url, code=303)


@bp.route("/success")
@login_required
def success():
    """Landing page after Stripe redirects back. It only DISPLAYS the order state:
    it never marks anything as paid. That is done by the verified webhook."""
    order = order_service.get_user_order(current_user, request.args.get("order", ""))
    if order is None:
        abort(404)
    attempt = request.args.get("n", 0, type=int)
    return render_template(
        "checkout/success.html", order=order, attempt=attempt,
        webhook_ready=stripe_service.webhook_configured(),
    )


@bp.route("/cancel")
@login_required
def cancel():
    order = order_service.get_user_order(current_user, request.args.get("order", ""))
    return render_template("checkout/cancel.html", order=order)


@webhook_bp.route("/stripe", methods=["POST"])
@csrf.exempt  # Stripe cannot send a CSRF token; the signature check protects this route
def stripe_webhook():
    payload = request.get_data()  # raw bytes: the signature is computed over these
    signature = request.headers.get("Stripe-Signature", "")
    try:
        event = stripe_service.construct_event(payload, signature)
    except stripe_service.StripeNotConfigured:
        return jsonify(error="webhook secret not configured"), 503
    except (ValueError, stripe.SignatureVerificationError):
        return jsonify(error="invalid payload or signature"), 400

    try:
        status = order_service.handle_stripe_event(event)
    except Exception:
        log.exception("Webhook processing failed for event %s", event.get("id"))
        return jsonify(error="processing failed"), 500  # Stripe will retry
    return jsonify(status=status), 200
