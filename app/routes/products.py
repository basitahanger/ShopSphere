from flask import Blueprint, abort, current_app, render_template, request

from app.extensions import db
from app.models import Category, Product

bp = Blueprint("products", __name__, url_prefix="/products")

SORTS = {
    "featured": ("Featured", (Product.is_featured.desc(), Product.id)),
    "price_asc": ("Price: low to high", (Product.price_minor.asc(), Product.id)),
    "price_desc": ("Price: high to low", (Product.price_minor.desc(), Product.id)),
    "newest": ("Newest", (Product.created_at.desc(), Product.id.desc())),
}


@bp.route("/")
def catalogue():
    q = request.args.get("q", "").strip()[:100]
    category_slug = request.args.get("category", "").strip()
    sort = request.args.get("sort", "featured")
    if sort not in SORTS:
        sort = "featured"
    page = request.args.get("page", 1, type=int)

    query = db.select(Product).filter_by(is_active=True)
    if q:
        # autoescape=True stops "%" and "_" in the search text acting as wildcards
        query = query.where(
            Product.name.icontains(q, autoescape=True)
            | Product.description.icontains(q, autoescape=True)
        )
    active_category = None
    if category_slug:
        active_category = db.session.execute(
            db.select(Category).filter_by(slug=category_slug)
        ).scalar_one_or_none()
        if active_category:
            query = query.where(Product.category_id == active_category.id)
    query = query.order_by(*SORTS[sort][1])

    pagination = db.paginate(
        query, page=max(page, 1), per_page=current_app.config["PRODUCTS_PER_PAGE"], error_out=False
    )
    categories = db.session.execute(db.select(Category).order_by(Category.name)).scalars().all()
    return render_template(
        "products/catalogue.html", pagination=pagination, products=pagination.items,
        categories=categories, active_category=active_category, q=q, sort=sort,
        sorts={key: value[0] for key, value in SORTS.items()},
    )


@bp.route("/<slug>")
def detail(slug):
    product = db.session.execute(
        db.select(Product).filter_by(slug=slug, is_active=True)
    ).scalar_one_or_none()
    if product is None:
        abort(404)
    max_qty = min(current_app.config["MAX_QTY_PER_LINE"], product.stock_quantity)
    return render_template("products/detail.html", product=product, max_qty=max_qty)
