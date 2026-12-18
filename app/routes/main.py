from flask import Blueprint, render_template

from app.extensions import db
from app.models import Category, Product

bp = Blueprint("main", __name__)


@bp.route("/")
def home():
    featured = db.session.execute(
        db.select(Product).filter_by(is_active=True, is_featured=True).order_by(Product.id).limit(4)
    ).scalars().all()
    categories = db.session.execute(db.select(Category).order_by(Category.name)).scalars().all()
    return render_template("main/home.html", featured=featured, categories=categories)
