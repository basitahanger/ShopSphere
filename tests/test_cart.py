from app.extensions import db
from app.models import CartItem, User
from tests.conftest import add_to_cart, login, product, register


def test_guest_add_update_remove(app, client):
    mug = product("stoneware-mug")
    add_to_cart(client, "stoneware-mug", 2)
    html = client.get("/cart/").get_data(as_text=True)
    assert "Stoneware Mug" in html and "₹1,798.00" in html        # 2 x 899
    client.post("/cart/update", data={"product_id": mug.id, "quantity": 3})
    assert "₹2,697.00" in client.get("/cart/").get_data(as_text=True)
    client.post("/cart/remove", data={"product_id": mug.id})
    assert "Your cart is empty" in client.get("/cart/").get_data(as_text=True)


def test_update_to_zero_removes(app, client):
    add_to_cart(client, "stoneware-mug")
    client.post("/cart/update", data={"product_id": product("stoneware-mug").id, "quantity": 0})
    assert "Your cart is empty" in client.get("/cart/").get_data(as_text=True)


def test_invalid_quantities_rejected(app, client):
    for bad in ("0", "-1", "abc", "2.5", "", "11", "999999"):
        resp = add_to_cart(client, "stoneware-mug", bad)
        assert resp.status_code == 302
    assert "Your cart is empty" in client.get("/cart/").get_data(as_text=True)


def test_stock_limit_enforced(app, client):
    lamp = product("brass-table-lamp")
    lamp.stock_quantity = 2
    db.session.commit()
    add_to_cart(client, "brass-table-lamp", 2)
    add_to_cart(client, "brass-table-lamp", 1)       # would be 3 > stock 2
    client.post("/cart/update", data={"product_id": lamp.id, "quantity": 5})
    html = client.get("/cart/").get_data(as_text=True)
    assert 'value="2"' in html


def test_cannot_add_out_of_stock_or_inactive(app, client):
    add_to_cart(client, "steel-water-bottle")        # stock 0
    pen = product("brass-fountain-pen")
    pen.is_active = False
    db.session.commit()
    add_to_cart(client, "brass-fountain-pen")
    assert "Your cart is empty" in client.get("/cart/").get_data(as_text=True)
    resp = client.post("/cart/add", data={"product_id": 99999, "quantity": 1})
    assert resp.status_code == 302


def test_cart_is_get_safe(app, client):
    assert client.get("/cart/add").status_code == 405
    assert client.get("/cart/remove").status_code == 405


def test_header_count(app, client):
    add_to_cart(client, "stoneware-mug", 2)
    add_to_cart(client, "canvas-tote-bag", 1)
    assert 'aria-label="3 items in cart"' in client.get("/").get_data(as_text=True)


def test_guest_cart_merges_into_database_on_login(app, client):
    register(client)
    client.post("/logout")
    add_to_cart(client, "stoneware-mug", 2)
    login(client)
    user = db.session.execute(db.select(User)).scalar_one()
    items = db.session.execute(db.select(CartItem).filter_by(user_id=user.id)).scalars().all()
    assert [(i.product.slug, i.quantity) for i in items] == [("stoneware-mug", 2)]


def test_authenticated_cart_persists_across_sessions(app, client):
    register(client)
    add_to_cart(client, "canvas-tote-bag", 1)
    client.post("/logout")
    login(client)
    assert "Canvas Tote Bag" in client.get("/cart/").get_data(as_text=True)


def test_stale_inactive_product_dropped_from_cart(app, client):
    register(client)
    add_to_cart(client, "wool-beanie")
    product("wool-beanie").is_active = False
    db.session.commit()
    assert "Your cart is empty" in client.get("/cart/").get_data(as_text=True)
