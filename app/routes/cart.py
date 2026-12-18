from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.services import cart_service
from app.services.cart_service import CartError
from app.utils import safe_next

bp = Blueprint("cart", __name__, url_prefix="/cart")


def _user():
    """The logged-in user, or None for guests (they use the session cart)."""
    return current_user if current_user.is_authenticated else None


@bp.route("/")
def view():
    lines = cart_service.get_lines(_user())
    subtotal = cart_service.subtotal_minor(lines)
    has_problem = any(line.stock_problem for line in lines)
    return render_template("cart/cart.html", lines=lines, subtotal=subtotal, has_problem=has_problem)


@bp.route("/add", methods=["POST"])
def add():
    try:
        product = cart_service.add_item(
            _user(), request.form.get("product_id"), request.form.get("quantity", 1)
        )
        flash(f"Added {product.name} to your cart.", "success")
    except CartError as exc:
        flash(str(exc), "error")
    return redirect(safe_next(url_for("cart.view")))


@bp.route("/update", methods=["POST"])
def update():
    try:
        cart_service.set_quantity(
            _user(), request.form.get("product_id"), request.form.get("quantity")
        )
        flash("Cart updated.", "success")
    except CartError as exc:
        flash(str(exc), "error")
    return redirect(url_for("cart.view"))


@bp.route("/remove", methods=["POST"])
def remove():
    try:
        cart_service.remove_item(_user(), request.form.get("product_id"))
        flash("Item removed.", "success")
    except CartError as exc:
        flash(str(exc), "error")
    return redirect(url_for("cart.view"))
