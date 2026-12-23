import json
import pytest
from sqlalchemy import text

from app.config import settings
from app.lifecycle import advance_due
from app.security import hash_token

ORDERS = "/api/orders"
PREVIEW = ORDERS + "/preview"


def login(client):
    token = client.post("/api/eval/token", json=dict(
        city="Bengaluru", diet="veg", budget=500, allergens=["peanut"]
    )).json()["token"]
    client.headers["Authorization"] = "Bearer " + token


@pytest.fixture
def checkout(api, monkeypatch):
    client, db = api
    monkeypatch.setattr(settings, "enable_eval_endpoint", True)
    login(client)
    assert client.post("/api/cart/items", json={"dish_id": "D0001"}).status_code == 200
    return client, db


def confirm(client):
    result = client.post(PREVIEW, json={})
    assert result.status_code == 200
    assert result.json()["total_paise"] == 34300
    assert result.json()["eta_minutes"] >= 10
    return {"confirmation_id": result.json()["confirmation_id"]}


def error(response, code):
    assert response.status_code >= 400
    assert response.json()["error"]["code"] == code


def test_stale_and_expired(checkout):
    client, db = checkout
    assert client.post(ORDERS, json={}).status_code == 422
    old = confirm(client)
    new = confirm(client)
    error(client.post(ORDERS, json=old), "CONFIRMATION_INVALID")
    db.execute(text("""UPDATE order_quotes SET expires_at=now()-interval '1 minute'
                       WHERE confirmation_hash=:digest"""),
               dict(digest=hash_token(new["confirmation_id"])))
    error(client.post(ORDERS, json=new), "CONFIRMATION_EXPIRED")
    old = confirm(client)
    client.patch("/api/me/profile", json={"diet": "eggetarian"})
    error(client.post(ORDERS, json=old), "CONFIRMATION_INVALID")
    old = confirm(client)
    client.patch("/api/cart/items/D0001", json={"quantity": 1})
    error(client.post(ORDERS, json=old), "CONFIRMATION_INVALID")
    old = confirm(client)
    db.execute(text("UPDATE dishes SET price_paise=12345 WHERE source_id='D0001'"))
    error(client.post(ORDERS, json=old), "CONFIRMATION_INVALID")
    db.execute(text("UPDATE dishes SET is_available=false WHERE source_id='D0001'"))
    error(client.post(ORDERS, json=old), "DISH_UNAVAILABLE")
    error(client.post(PREVIEW, json={}), "DISH_UNAVAILABLE")


def test_confirmation_and_isolation(checkout):
    client, db = checkout
    body = confirm(client)
    owner = client.headers["Authorization"]
    login(client)
    other = client.headers["Authorization"]
    error(client.post(ORDERS, json=body), "CONFIRMATION_INVALID")
    client.headers["Authorization"] = owner
    keyed = dict(**body, idempotency_key="checkout")
    result = client.post(ORDERS, json=keyed)
    assert result.status_code == 201
    assert client.post(ORDERS, json=keyed).json() == result.json()
    error(client.post(ORDERS, json=dict(keyed, confirmation_id="different")), "IDEMPOTENCY_CONFLICT")
    error(client.post(ORDERS, json=body), "CONFIRMATION_ALREADY_USED")
    assert client.get("/api/cart").json()["items"] == []
    error(client.post(PREVIEW, json={}), "CART_EMPTY")
    path = ORDERS + "/" + result.json()["order_id"]
    assert client.get(path).json() == client.get(path + "/track").json()
    client.headers["Authorization"] = other
    assert client.get(path).status_code == client.get(path + "/track").status_code == 404
    assert client.post(path + "/cancel").status_code == 404
    client.headers["Authorization"] = owner
    assert client.post(path + "/cancel", json={"reason": "Changed plans"}).status_code == 200
    error(client.post(path + "/cancel"), "ORDER_NOT_CANCELLABLE")
    tracked = client.get(path).json()
    assert [e["status"] for e in tracked["timeline"]] == ["PLACED", "CANCELLED"]
    assert "next_update_at" not in tracked


def test_exact_confirmation_threshold(checkout):
    client, db = checkout
    db.execute(text("UPDATE dishes SET price_paise=200000 WHERE source_id='D0001'"))
    result = client.post(PREVIEW, json={"approved_total_paise": 200000})
    assert result.status_code == 200
    quote = result.json()
    assert not quote["requires_high_value_ack"]
    placed = client.post(ORDERS, json={"confirmation_id": quote["confirmation_id"]})
    assert placed.status_code == 201
    assert placed.json()["total_paise"] == 200000


def test_order_stream_isolation_and_replay(checkout):
    client, db = checkout
    oid = client.post(ORDERS, json=confirm(client)).json()["order_id"]
    path = f"{ORDERS}/{oid}"
    events = path + "/events"
    first = db.scalar(text("SELECT id FROM order_events WHERE order_id=:id"), {"id":oid})
    auth = client.headers.pop("Authorization")
    assert client.get(events).status_code == 401
    login(client)
    assert client.get(events).status_code == 404
    client.headers["Authorization"] = auth
    assert client.get(events, headers={"Last-Event-ID":"-1"}).status_code == 422
    assert client.get(events, headers={"Last-Event-ID":str(first+99)}).status_code == 400
    db.execute(text("UPDATE orders SET next_transition_at=clock_timestamp() WHERE id=:id"), {"id":oid})
    advance_due(db, order_id=oid)
    assert client.post(path+"/cancel").status_code == 200
    replay = client.get(events,headers={"Last-Event-ID":str(first)})
    assert replay.headers["content-type"].startswith("text/event-stream")
    assert replay.headers["x-accel-buffering"] == "no"
    data = [json.loads(line[6:]) for line in replay.text.splitlines() if line.startswith("data: ")]
    assert [row["status"] for row in data] == ["ACCEPTED","CANCELLED"]
    assert all(row["order_id"] == oid and set(row) == {"order_id","status","at"} for row in data)
    assert client.get(events).text.count("event: order_status") == 1
    last = replay.text.split("id: ")[-1].splitlines()[0]
    assert client.get(events,headers={"Last-Event-ID":last}).status_code == 204


def test_large_order(checkout):
    client, db = checkout
    client.patch("/api/cart/items/D0001", json={"quantity": 6}, headers={"X-Stage-Over-Budget": "true"})
    for data in ({}, {"approved_total_paise": 205799}):
        result = client.post(PREVIEW, json=data)
        error(result, "BUDGET_EXCEEDED")
        assert "confirmation_id" not in result.text
    quote = client.post(PREVIEW, json={"approved_total_paise": 205800}).json()
    assert quote["requires_high_value_ack"]
    body = dict(confirmation_id=quote["confirmation_id"], idempotency_key="first")
    error(client.post(ORDERS, json=dict(body, challenge_id="invented")), "CONFIRMATION_INVALID")
    result = client.post(ORDERS, json=body)
    error(result, "HIGH_VALUE_CONFIRMATION_REQUIRED")
    challenge = result.json()["error"]["details"]["challenge_id"]
    assert client.get("/api/cart").json()["total_paise"] == 205800
    error(client.post(ORDERS, json=dict(body, challenge_id="wrong")), "CONFIRMATION_INVALID")
    error(client.post(ORDERS, json=dict(body, challenge_id=challenge)), "IDEMPOTENCY_CONFLICT")
    second = dict(body, challenge_id=challenge, idempotency_key="second")
    receipt = client.post(ORDERS, json=second)
    assert receipt.status_code == 201 and receipt.json()["total_paise"] == 205800
    assert client.get("/api/me").json()["default_budget_paise"] == 50000


@pytest.mark.parametrize("cancel_early", [True, False])
def test_worker(checkout, cancel_early):
    client, db = checkout
    oid = client.post(ORDERS, json=confirm(client)).json()["order_id"]
    path = ORDERS + "/" + oid
    for status in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
        db.execute(text("UPDATE orders SET next_transition_at=clock_timestamp() WHERE id=:id"), {"id": oid})
        assert advance_due(db, order_id=oid) == 1
        tracked = client.get(path).json()
        assert tracked["status"] == tracked["timeline"][-1]["status"] == status
        if cancel_early:
            assert client.post(path + "/cancel").status_code == 200
            break
        if status == "PREPARING":
            error(client.post(path + "/cancel"), "ORDER_NOT_CANCELLABLE")
    assert advance_due(db, order_id=oid) == 0
    assert "next_update_at" not in client.get(path).json()
