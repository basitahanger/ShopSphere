from app.extensions import db
from tests.conftest import product


def test_home_not_empty(app, client):
    html = client.get("/").get_data(as_text=True)
    assert "Featured" in html and "Stoneware Mug" in html


def test_catalogue_and_pagination(app, client):
    page1 = client.get("/products/").get_data(as_text=True)
    page2 = client.get("/products/?page=2").get_data(as_text=True)
    assert "Stoneware Mug" in page1 and "Page 1 of 2" in page1
    assert "Page 2 of 2" in page2


def test_search_category_and_sort(app, client):
    html = client.get("/products/?q=notebook").get_data(as_text=True)
    assert "Dot-Grid Notebook" in html and "Stoneware Mug" not in html
    html = client.get("/products/?category=apparel").get_data(as_text=True)
    assert "Canvas Tote Bag" in html and "Stoneware Mug" not in html
    html = client.get("/products/?sort=price_asc").get_data(as_text=True)
    assert html.index("Dot-Grid Notebook") < html.index("Stoneware Mug")
    html = client.get("/products/?sort=price_desc").get_data(as_text=True)
    assert html.index("Brass Table Lamp") < html.index("Brass Fountain Pen")


def test_search_wildcards_are_literal(app, client):
    # An unescaped "_" would match every product; escaped, it matches nothing.
    assert "No products matched" in client.get("/products/?q=_").get_data(as_text=True)


def test_empty_result_state(app, client):
    assert "No products matched" in client.get("/products/?q=zzzzzz").get_data(as_text=True)


def test_detail_page_and_inactive_product(app, client):
    assert client.get("/products/stoneware-mug").status_code == 200
    product("stoneware-mug").is_active = False
    db.session.commit()
    assert client.get("/products/stoneware-mug").status_code == 404
    assert client.get("/products/does-not-exist").status_code == 404


def test_out_of_stock_shown(app, client):
    html = client.get("/products/steel-water-bottle").get_data(as_text=True)
    assert "out of stock" in html.lower()


def test_price_formatting(app, client):
    assert "₹899.00" in client.get("/products/stoneware-mug").get_data(as_text=True)


def test_custom_404(app, client):
    resp = client.get("/nope")
    assert resp.status_code == 404 and b"Page not found" in resp.data


def test_seed_is_idempotent(app):
    from app.models import Category, Product
    from app.seed_data import seed_database
    before = (db.session.query(Product).count(), db.session.query(Category).count())
    assert seed_database() == 0
    assert (db.session.query(Product).count(), db.session.query(Category).count()) == before
