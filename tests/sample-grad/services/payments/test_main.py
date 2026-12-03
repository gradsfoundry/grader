import os

os.environ["PAYMENTS_API_KEY"] = "test-key"

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

client = TestClient(app)
GOOD = {"X-API-Key": "test-key"}


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_approves_a_normal_card():
    r = client.post("/payments", headers=GOOD, json={"order_id": 1, "amount": 250, "card_number": "4111111111111111"})
    assert r.status_code == 200
    assert r.json()["status"] == "approved"


def test_declines_the_test_card():
    r = client.post("/payments", headers=GOOD, json={"order_id": 1, "amount": 250, "card_number": "4000000000000002"})
    assert r.json()["status"] == "declined"


def test_rejects_a_wrong_api_key():
    r = client.post("/payments", headers={"X-API-Key": "wrong"}, json={"order_id": 1, "amount": 250, "card_number": "4111111111111111"})
    assert r.status_code == 401
