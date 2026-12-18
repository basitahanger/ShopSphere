"""Cart logic.

* Guests keep their cart in the Flask session  ({"product_id": quantity}).
* Logged-in users keep it in the database (CartItem rows).
* After login the guest cart is merged into the database cart.

The cart NEVER stores prices. Prices are always read from the Product row.
"""
from dataclasses import dataclass

from flask import current_app, session
from sqlalchemy import func

from app.extensions import db
from app.models import CartItem, Product


class CartError(Exception):
    """Raised with a friendly message when a cart action is not allowed."""


@dataclass
class CartLine:
    product: Product
    quantity: int

    @property
    def line_total_minor(self):
        return self.product.price_minor * self.quantity

    @property
    def stock_problem(self):
        """Message if the line can't currently be fulfilled, else None."""
        if self.product.stock_quantity < self.quantity:
            if self.product.stock_quantity == 0:
                return "Out of stock"
            return f"Only {self.product.stock_quantity} left in stock"
        return None


# ---------------------------------------------------------------- helpers
def _max_qty():
    return current_app.config["MAX_QTY_PER_LINE"]


def _parse_quantity(raw, allow_zero=False):
    try:
        quantity = int(str(raw).strip())
    except (TypeError, ValueError):
        raise CartError("Quantity must be a whole number.")
    minimum = 0 if allow_zero else 1
    if quantity < minimum:
        raise CartError("Quantity must be at least 1." if not allow_zero else "Quantity cannot be negative.")
    if quantity > _max_qty():
        raise CartError(f"You can order at most {_max_qty()} of one item.")
    return quantity


def _get_active_product(product_id):
    try:
        product = db.session.get(Product, int(product_id))
    except (TypeError, ValueError):
        product = None
    if product is None or not product.is_active:
        raise CartError("That product is not available.")
    return product


def _guest_cart():
    return session.get("cart", {})


def _current_quantity(user, product_id):
    if user is not None:
        item = db.session.execute(
            db.select(CartItem).filter_by(user_id=user.id, product_id=product_id)
        ).scalar_one_or_none()
        return item.quantity if item else 0
    return int(_guest_cart().get(str(product_id), 0))


def _store_quantity(user, product_id, quantity):
    """Write the quantity (0 removes the line)."""
    if user is not None:
        item = db.session.execute(
            db.select(CartItem).filter_by(user_id=user.id, product_id=product_id)
        ).scalar_one_or_none()
        if quantity == 0:
            if item:
                db.session.delete(item)
        elif item:
            item.quantity = quantity
        else:
            db.session.add(CartItem(user_id=user.id, product_id=product_id, quantity=quantity))
        db.session.commit()
    else:
        cart = dict(_guest_cart())
        if quantity == 0:
            cart.pop(str(product_id), None)
        else:
            cart[str(product_id)] = quantity
        session["cart"] = cart  # re-assigning marks the session as modified


# ------------------------------------------------------------- public API
def add_item(user, product_id, quantity):
    quantity = _parse_quantity(quantity)
    product = _get_active_product(product_id)
    if product.stock_quantity <= 0:
        raise CartError(f"{product.name} is out of stock.")
    new_total = _current_quantity(user, product.id) + quantity
    if new_total > _max_qty():
        raise CartError(f"You can order at most {_max_qty()} of one item.")
    if new_total > product.stock_quantity:
        raise CartError(f"Only {product.stock_quantity} of {product.name} in stock.")
    _store_quantity(user, product.id, new_total)
    return product


def set_quantity(user, product_id, quantity):
    quantity = _parse_quantity(quantity, allow_zero=True)
    if quantity == 0:
        return remove_item(user, product_id)
    product = _get_active_product(product_id)
    if quantity > product.stock_quantity:
        raise CartError(f"Only {product.stock_quantity} of {product.name} in stock.")
    if _current_quantity(user, product.id) == 0:
        raise CartError("That item is not in your cart.")
    _store_quantity(user, product.id, quantity)
    return product


def remove_item(user, product_id):
    try:
        product_id = int(product_id)
    except (TypeError, ValueError):
        raise CartError("That item is not in your cart.")
    _store_quantity(user, product_id, 0)
    return None


def get_lines(user):
    """Current cart as a list of CartLine. Inactive/deleted products are dropped."""
    lines = []
    if user is not None:
        items = db.session.execute(
            db.select(CartItem).filter_by(user_id=user.id).order_by(CartItem.id)
        ).scalars().all()
        stale = False
        for item in items:
            if item.product is None or not item.product.is_active:
                db.session.delete(item)
                stale = True
            else:
                lines.append(CartLine(item.product, item.quantity))
        if stale:
            db.session.commit()
    else:
        for pid, qty in _guest_cart().items():
            product = db.session.get(Product, int(pid))
            if product is not None and product.is_active:
                lines.append(CartLine(product, int(qty)))
    return lines


def subtotal_minor(lines):
    return sum(line.line_total_minor for line in lines)


def cart_count(user):
    """Total number of units in the cart (shown in the header)."""
    if user is not None:
        return db.session.scalar(
            db.select(func.coalesce(func.sum(CartItem.quantity), 0)).where(CartItem.user_id == user.id)
        )
    return sum(int(q) for q in _guest_cart().values())


def merge_session_cart(user):
    """Move the guest cart into the user's database cart (called right after login)."""
    guest = _guest_cart()
    for pid, qty in list(guest.items()):
        product = db.session.get(Product, int(pid))
        if product is None or not product.is_active:
            continue
        combined = _current_quantity(user, product.id) + int(qty)
        combined = min(combined, _max_qty(), product.stock_quantity)
        if combined > 0:
            _store_quantity(user, product.id, combined)
    session.pop("cart", None)
