from app.extensions import db
from app.models import User
from tests.conftest import login, register


def test_app_starts_and_tables_exist(app, client):
    assert client.get("/").status_code == 200
    assert db.session.execute(db.select(db.func.count(User.id))).scalar() == 0


def test_register_hashes_password_and_logs_in(app, client):
    resp = register(client, email="  New@Example.COM ")
    assert resp.status_code == 302
    user = db.session.execute(db.select(User)).scalar_one()
    assert user.email == "new@example.com"            # normalised
    assert user.password_hash != "Passw0rd!"          # never plaintext
    assert user.check_password("Passw0rd!")
    assert client.get("/account/").status_code == 200  # logged in


def test_duplicate_email_rejected(app, client):
    register(client)
    client.post("/logout")
    resp = register(client, email="A@EXAMPLE.com")
    assert resp.status_code == 200
    assert b"already exists" in resp.data
    assert db.session.execute(db.select(db.func.count(User.id))).scalar() == 1


def test_weak_or_mismatched_password_rejected(app, client):
    resp = client.post("/register", data={"name": "A", "email": "x@example.com",
                                          "password": "onlyletters", "confirm_password": "onlyletters"})
    assert b"letter and one number" in resp.data
    resp = client.post("/register", data={"name": "Al", "email": "x@example.com",
                                          "password": "Passw0rd!", "confirm_password": "Different1"})
    assert b"do not match" in resp.data


def test_login_logout(app, client):
    register(client)
    client.post("/logout")
    assert client.get("/account/").status_code == 302
    assert login(client, password="wrong-pass1").status_code == 200   # stays on form
    assert login(client).status_code == 302
    assert client.get("/account/").status_code == 200
    client.post("/logout")
    assert client.get("/account/").status_code == 302


def test_protected_pages_redirect_to_login(app, client):
    for url in ("/account/", "/checkout/", "/account/orders/SS-X"):
        resp = client.get(url)
        assert resp.status_code == 302 and "/login" in resp.headers["Location"]
    assert client.post("/checkout/create-session").status_code == 302


def test_open_redirect_is_blocked(app, client):
    register(client)
    client.post("/logout")
    resp = client.post("/login?next=//evil.example.com", data={"email": "a@example.com", "password": "Passw0rd!"})
    assert resp.headers["Location"] == "/"
    client.post("/logout")
    resp = client.post("/login?next=/cart/", data={"email": "a@example.com", "password": "Passw0rd!"})
    assert resp.headers["Location"] == "/cart/"


def test_csrf_is_enforced_when_enabled():
    from app import create_app
    from config import TestConfig

    class CsrfOn(TestConfig):
        WTF_CSRF_ENABLED = True
    app = create_app(CsrfOn)
    resp = app.test_client().post("/cart/add", data={"product_id": 1, "quantity": 1})
    assert resp.status_code == 400
