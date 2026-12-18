from flask import Blueprint, abort, render_template
from flask_login import current_user, login_required

from app.services import order_service

bp = Blueprint("account", __name__, url_prefix="/account")


@bp.route("/")
@login_required
def overview():
    return render_template("account/overview.html", orders=current_user.orders)


@bp.route("/orders/<order_number>")
@login_required
def order_detail(order_number):
    # Looks up by number AND owner, so other users' orders give a 404.
    order = order_service.get_user_order(current_user, order_number)
    if order is None:
        abort(404)
    return render_template("account/order_detail.html", order=order)
