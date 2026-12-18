"""Sample catalogue. Running seed_database() twice never creates duplicates."""
from flask import current_app

from app.extensions import db
from app.models import Category, Product

CATEGORIES = [("Home", "home"), ("Stationery", "stationery"),
              ("Apparel", "apparel"), ("Accessories", "accessories")]

# (name, slug, category slug, price in minor units (paise), featured, stock, short, long)
PRODUCTS = [
    ("Stoneware Mug", "stoneware-mug", "home", 89900, True, 40,
     "Hand-glazed mug with a soft matte finish.",
     "A generous 320 ml mug thrown in stoneware and finished with a matte glaze. Dishwasher and microwave safe. Each piece varies slightly in tone."),
    ("Soy Wax Candle", "soy-wax-candle", "home", 119900, True, 30,
     "Slow-burning candle with a quiet cedar scent.",
     "Poured by hand in small batches with natural soy wax and a cotton wick. Around 45 hours of burn time in a reusable glass jar."),
    ("Ceramic Plant Pot", "ceramic-plant-pot", "home", 74900, False, 25,
     "Minimal pot with a drainage hole and saucer.",
     "A 15 cm glazed ceramic pot with a drainage hole and matching saucer. Suits small succulents and herbs."),
    ("Brass Table Lamp", "brass-table-lamp", "home", 349900, False, 8,
     "Warm, focused light for a desk or bedside.",
     "A compact lamp with a brushed brass finish and a linen shade. Takes a standard E27 bulb (not included)."),
    ("Dot-Grid Notebook", "dot-grid-notebook", "stationery", 44900, True, 60,
     "A5 notebook with 120 pages of dotted paper.",
     "Lay-flat binding, 100 gsm ivory paper that handles fountain pens well, and a ribbon bookmark."),
    ("Brass Fountain Pen", "brass-fountain-pen", "stationery", 189900, False, 15,
     "Weighty pen with a smooth medium nib.",
     "A solid brass body that develops a gentle patina over time. Uses standard international cartridges or a converter."),
    ("Recycled Paper Planner", "recycled-paper-planner", "stationery", 59900, False, 35,
     "Undated weekly planner on recycled paper.",
     "Undated weekly spreads so you can start any month. Printed on 100% recycled paper with a soft cover."),
    ("Organic Cotton Tee", "organic-cotton-tee", "apparel", 129900, True, 50,
     "Relaxed everyday tee in heavyweight cotton.",
     "Made from 220 gsm organic cotton with a relaxed fit. Pre-washed to limit shrinkage. Machine wash cool."),
    ("Canvas Tote Bag", "canvas-tote-bag", "apparel", 69900, False, 45,
     "Sturdy tote with an inner pocket.",
     "A roomy tote in heavy natural canvas with reinforced handles and a zip pocket inside."),
    ("Wool Beanie", "wool-beanie", "apparel", 79900, False, 20,
     "Soft merino blend, warm without the itch.",
     "A close-fitting ribbed beanie in a merino and recycled-fibre blend. One size fits most."),
    ("Leather Card Holder", "leather-card-holder", "accessories", 149900, False, 18,
     "Slim holder for cards and a few notes.",
     "Vegetable-tanned leather with four card slots and a centre pocket. Ages beautifully with use."),
    ("Steel Water Bottle", "steel-water-bottle", "accessories", 99900, True, 0,
     "Insulated 500 ml bottle, keeps drinks cold for a day.",
     "Double-wall stainless steel with a leak-proof cap. Keeps drinks cold for 24 hours or hot for 12."),
]


def seed_database():
    """Insert missing categories/products. Returns how many products were added."""
    currency = current_app.config["CURRENCY"]
    categories = {}
    for name, slug in CATEGORIES:
        category = db.session.execute(db.select(Category).filter_by(slug=slug)).scalar_one_or_none()
        if category is None:
            category = Category(name=name, slug=slug)
            db.session.add(category)
            db.session.flush()
        categories[slug] = category

    added = 0
    for name, slug, cat_slug, price, featured, stock, short, long_text in PRODUCTS:
        exists = db.session.execute(db.select(Product.id).filter_by(slug=slug)).first()
        if exists:
            continue
        db.session.add(Product(
            category_id=categories[cat_slug].id, name=name, slug=slug,
            short_description=short, description=long_text, price_minor=price,
            currency=currency, image_path=f"images/products/{slug}.svg",
            stock_quantity=stock, is_featured=featured, is_active=True,
        ))
        added += 1
    db.session.commit()
    return added
