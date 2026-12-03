import os
import tempfile

# A fresh database file, just for the tests
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(main.app)


def fake_charge(order_id, amount, card_number):
    """Stands in for the payments service, so these tests only test orders."""
    return {"status": "declined" if card_number == "4000000000000002" else "approved"}


main.charge = fake_charge


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_lists_products():
    products = client.get("/products").json()
    assert len(products) > 0
    assert {"id", "name", "price"} <= products[0].keys()


def test_places_and_finds_an_order():
    r = client.post("/orders", json={"product_id": 1, "quantity": 2, "card_number": "4111111111111111"})
    assert r.status_code == 201
    order = r.json()
    assert order["status"] == "paid"
    assert order["total"] == 2 * main.PRODUCTS[1]["price"]
    assert client.get(f"/orders/{order['id']}").json() == order


def test_declined_card():
    r = client.post("/orders", json={"product_id": 1, "quantity": 1, "card_number": "4000000000000002"})
    assert r.json()["status"] == "payment declined"


def test_unknown_product():
    r = client.post("/orders", json={"product_id": 999, "quantity": 1, "card_number": "4111111111111111"})
    assert r.status_code == 404


def test_quantity_must_be_positive():
    r = client.post("/orders", json={"product_id": 1, "quantity": -3, "card_number": "4111111111111111"})
    assert r.status_code == 422
