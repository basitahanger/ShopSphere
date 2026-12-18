"""ShopSphere application factory."""
import logging
import os

from flask import Flask, render_template
from flask_wtf.csrf import CSRFError

from app.extensions import csrf, db, login_manager
from app.utils import format_money


def create_app(config_object="config.Config"):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_object)
    os.makedirs(app.instance_path, exist_ok=True)
    logging.basicConfig(level=logging.INFO)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app.routes import account, auth, cart, checkout, main, products
    app.register_blueprint(main.bp)
    app.register_blueprint(products.bp)
    app.register_blueprint(cart.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(account.bp)
    app.register_blueprint(checkout.bp)
    app.register_blueprint(checkout.webhook_bp)

    _register_template_helpers(app)
    _register_error_handlers(app)
    _register_security_headers(app)
    _register_cli(app)

    with app.app_context():
        db.create_all()  # first run: tables are created automatically
        if app.config["SEED_ON_STARTUP"]:
            from app.seed_data import seed_database
            seed_database()
    return app


def _register_template_helpers(app):
    from flask_login import current_user
    from app.services import cart_service, stripe_service

    app.jinja_env.filters["money"] = format_money

    @app.context_processor
    def inject_globals():
        user = current_user if current_user.is_authenticated else None
        return {
            "cart_count": cart_service.cart_count(user),
            "currency_code": app.config["CURRENCY"].upper(),
            "stripe_test_mode": stripe_service.is_configured() and stripe_service.is_test_mode(),
        }


def _register_error_handlers(app):
    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(CSRFError)
    def csrf_error(_e):
        return render_template("errors/400.html"), 400

    @app.errorhandler(500)
    def server_error(_e):
        db.session.rollback()
        return render_template("errors/500.html"), 500


def _register_security_headers(app):
    @app.after_request
    def add_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        # form-action must allow Stripe because checkout redirects there after a POST.
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "form-action 'self' https://checkout.stripe.com; frame-ancestors 'none'; base-uri 'self'",
        )
        if app.config["IS_PRODUCTION"]:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response


def _register_cli(app):
    @app.cli.command("seed")
    def seed_command():
        """Add the sample products:  flask --app run seed"""
        from app.seed_data import seed_database
        print(f"New products added: {seed_database()}")
