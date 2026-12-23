import pytest
from sqlalchemy import text

from app.config import settings

URL = "/api/cart"
ITEMS = URL + "/items"


def login(client, **fields):
    profile = dict(city="Bengaluru", diet="veg", allergens=["peanut"], budget=5000)
    token = client.post("/api/eval/token", json={**profile, **fields}).json()["token"]
    client.headers["Authorization"] = "Bearer " + token


@pytest.fixture
def cart(api, monkeypatch):
    client, db = api
    monkeypatch.setattr(settings, "enable_eval_endpoint", True)
    login(client)
    return client, db


def test_edits(cart):
    client, db = cart
    empty = client.get(URL).json()
    assert empty["cart_version"] == empty["total_paise"] == 0
    first = client.post(ITEMS, json=dict(dish_id="D0001", expected_version=0)).json()
    assert first["total_paise"] == 34300
    added = client.post(ITEMS, json=dict(dish_id="D0001", quantity=2)).json()
    assert added["items"][0]["quantity"] == 3 and added["total_paise"] == 102900
    swap = dict(operation="replace", dish_id="D0005", replace_dish_id="D0001")
    replaced = client.post(ITEMS, json=swap).json()
    assert replaced["items"][0]["quantity"] == 3 and replaced["total_paise"] == 85800
    assert replaced["cart_version"] == 3
    assert client.patch(ITEMS + "/D0005?expected_version=2", json={"quantity": 1}).status_code == 409
    assert client.delete(URL + "?expected_version=0").status_code == 409
    assert client.get(URL).json() == replaced
    changed = client.patch(ITEMS + "/D0005?expected_version=3", json={"quantity": 2}).json()
    assert changed["total_paise"] == 57200
    client.post(ITEMS, json=dict(dish_id="D0001"))
    assert client.delete(ITEMS + "/D0005").json()["total_paise"] == 34300
    assert client.post(ITEMS, json=dict(operation="remove", dish_id="D0001")).json()["items"] == []
    assert client.delete(URL).json()["cart_version"] == 8


def test_isolation_and_atomicity(cart):
    client, _ = cart
    client.post(ITEMS, json={"dish_id": "D0001"})
    saved = client.post(ITEMS, json={"dish_id": "D0005"}).json()
    assert len(saved["items"]) == 2
    for key, code in [("D0002", "DIET_RESTRICTION"), ("D0010", "ALLERGEN_RESTRICTION"),
                      ("D0026", "RESTAURANT_MISMATCH"), ("D0005", "STATE_CONFLICT"),
                      ("D9999", "RESOURCE_NOT_FOUND")]:
        failed = client.post(ITEMS, json=dict(operation="replace", replace_dish_id="D0001", dish_id=key))
        assert failed.json()["error"]["code"] == code
        assert client.get(URL).json() == saved
    for invalid in [{"quantity": 99}, {"quantity": 0}, {"quantity": True}, {"quantity": 100},
                    {"quantity": "2"}, {"operation": "set"}, {"operation": "replace"},
                    {"operation": "remove", "quantity": 1}, {"user_id": "x"},
                    {"unit_price_paise": 0}, {"constraints": {"allergens": ["unknown"]}}]:
        assert client.post(ITEMS, json={"dish_id": "D0001", **invalid}).status_code == 422
    auth = client.headers.pop("Authorization")
    assert client.get(URL).status_code == 401
    assert client.post(ITEMS, json={"dish_id": "D0001"}).status_code == 401
    login(client)
    assert client.get(URL).json()["items"] == []
    assert client.delete(ITEMS + "/D0001").status_code == 404
    assert client.patch(ITEMS + "/D0001", json={"quantity": 1}).status_code == 404
    client.headers["Authorization"] = auth
    assert client.get(URL).json() == saved


def test_budget_and_constraints(cart):
    client, _ = cart
    login(client, budget=500)
    payload = dict(dish_id="D0001", quantity=2)
    error = client.post(ITEMS, json=payload).json()["error"]
    assert error["code"] == "BUDGET_EXCEEDED" and error["details"]["total_paise"] == 68600
    assert client.get(URL).json()["cart_version"] == 0
    client.headers["X-Stage-Over-Budget"] = "true"
    assert client.post(ITEMS, json=payload).json()["total_paise"] == 68600
    assert client.get("/api/me").json()["default_budget_paise"] == 50000
    client.delete(URL)
    rules = dict(budget=343, min_spice=2, max_spice=4, allergens=["tree nuts"])
    saved = client.post(ITEMS, json=dict(dish_id="D0001", constraints=rules)).json()
    assert saved["constraints"]["allergens"] == ["tree_nut"]
    for constraints, code in [({"budget": 5000}, "BUDGET_EXCEEDED"),
                              ({"max_eta_minutes": 1}, "ETA_EXCEEDED"),
                              ({"max_spice": 3}, "SPICE_RESTRICTION"),
                              ({"diet": "jain"}, "DIET_RESTRICTION")]:
        error = client.post(ITEMS, json=dict(dish_id="D0005", constraints=constraints)).json()["error"]
        assert error["code"] == code
        assert client.get(URL).json() == saved
    assert client.delete(URL).json()["constraints"] == {}


def test_revalidate(cart):
    client, db = cart
    assert client.post(ITEMS, json={"dish_id": "D0001"}).status_code == 200
    for sql, code in [
        ("UPDATE dishes SET allergen_status='UNKNOWN' WHERE source_id='D0001'", "ALLERGEN_DATA_UNKNOWN"),
        ("UPDATE dishes SET is_available=false WHERE source_id='D0001'", "DISH_UNAVAILABLE"),
        ("UPDATE restaurants SET is_open=false WHERE source_id='R001'", "RESTAURANT_CLOSED"),
    ]:
        point = db.begin_nested()
        db.execute(text(sql))
        assert client.post(ITEMS, json={"dish_id": "D0005"}).json()["error"]["code"] == code
        point.rollback()
    db.execute(text("UPDATE dishes SET price_paise=12345 WHERE source_id='D0001'"))
    assert client.get(URL).json()["total_paise"] == 12345
    client.patch("/api/me/profile", json={"city": "Mumbai"})
    assert client.post(ITEMS, json={"dish_id": "D0005"}).json()["error"]["code"] == "CITY_MISMATCH"
    assert client.delete(URL).json()["items"] == []
