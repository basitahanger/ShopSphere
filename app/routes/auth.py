from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_user, logout_user, login_required

from app.extensions import db
from app.forms import LoginForm, RegisterForm
from app.models import User
from app.services import cart_service
from app.utils import safe_next

bp = Blueprint("auth", __name__)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(name=form.name.data.strip(), email=form.email.data.strip().lower())
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        cart_service.merge_session_cart(user)
        flash("Welcome to ShopSphere! Your account is ready.", "success")
        return redirect(safe_next(url_for("main.home")))
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = db.session.execute(db.select(User).filter_by(email=email)).scalar_one_or_none()
        if user is not None and user.check_password(form.password.data):
            login_user(user)
            cart_service.merge_session_cart(user)
            flash("You are now logged in.", "success")
            return redirect(safe_next(url_for("main.home")))
        # Same message for "no such user" and "wrong password"
        flash("Incorrect email or password.", "error")
    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.home"))
