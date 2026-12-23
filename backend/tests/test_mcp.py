from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import commerce_mcp
from app.config import settings
from app.models import AccessToken
from app.security import hash_token


@pytest.fixture
def rpc(api, monkeypatch):
    client, db = api
    monkeypatch.setattr(commerce_mcp, "SessionLocal",
                        lambda: Session(db, join_transaction_mode="create_savepoint"))
    monkeypatch.setattr(settings, "enable_eval_endpoint", True)
    client.headers["Accept"] = "application/json, text/event-stream"

    def issue():
        return client.post("/api/eval/token", json=dict(
            city="Bengaluru", diet="veg", budget=5000, allergens=["peanut"]
        )).json()["token"]

    def call(name, args=None, code=None):
        response = client.post("/mcp", json=dict(jsonrpc="2.0", id=1, method="tools/call",
                                                params=dict(name=name, arguments=args or {})))
        assert response.status_code == 200
        result = response.json()["result"]
        assert result["content"][0]["text"]
        data = result["structuredContent"]
        assert data.get("error", {}).get("code") == code, name
        assert result["isError"] == bool(code)
        return data

    return client, db, issue, call


def test_authentication(rpc):
    client, db, issue, call = rpc
    a, b = issue(), issue()
    for method in ("GET", "POST", "DELETE"):
        assert client.request(method, "/mcp").status_code == 401
    for token in ("invalid", a, b):
        client.headers["Authorization"] = "Bearer " + token
        if token == a:
            assert client.post("/mcp", headers={"Origin": "https://bad.invalid"}).status_code == 403
            call("view_cart")
            assert client.post("/api/auth/logout").status_code == 204
        if token == b:
            db.execute(AccessToken.__table__.update().where(
                AccessToken.token_hash == hash_token(b)
            ).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        assert client.post("/mcp").status_code == 401


def test_constraints_and_checkout(rpc):
    client, db, issue, call = rpc
    client.headers["Authorization"] = "Bearer " + issue()
    for args in ({"user_id": "other"}, {"max_price": 1.234}, {"constraints": {"min_spice": 6}}):
        call("search_restaurants", args, "INVALID_ARGUMENT")
    assert not call("search_restaurants", {"max_price": 0.29})["restaurants"]
    band = call("search_restaurants", {"min_price":343, "max_price":343})["restaurants"]
    assert band and all(row["match"]["price_paise"] == 34300 for row in band)
    call("search_restaurants", {"min_price":-1}, "INVALID_ARGUMENT")
    matches = call("search_restaurants", {"constraints": {"max_spice": 2, "budget": 300,
                                                           "diet": "nonveg"}})["restaurants"]
    assert matches and all(m["match"]["spice_level"] <= 2 and m["match"]["veg_type"] == "veg"
                           and m["match"]["price_paise"] <= 30000 for m in matches)
    call("add_to_cart", {"dish_id": "D0001", "price": 1}, "INVALID_ARGUMENT")
    item = {"dish_id": "D0001"}
    cart = call("add_to_cart", item)
    call("add_to_cart", {**item, "expected_version": 0}, "CART_VERSION_CHANGED")
    call("add_to_cart", {"dish_id": "D0002", "operation": "replace",
                         "replace_dish_id": "D0001"}, "DIET_RESTRICTION")
    assert call("view_cart") == cart
    old = call("preview_order")["confirmation_id"]
    db.execute(text("UPDATE order_quotes SET expires_at=now()-interval '1 minute' "
                    "WHERE confirmation_hash=:digest"), {"digest": hash_token(old)})
    call("place_order", {"confirmation_id": old}, "CONFIRMATION_EXPIRED")
    call("add_to_cart", {**item, "operation": "set", "quantity": 6})
    args = {"confirmation_id": call("preview_order")["confirmation_id"]}
    challenge = call("place_order", args, "HIGH_VALUE_CONFIRMATION_REQUIRED")
    args["challenge_id"] = challenge["error"]["details"]["challenge_id"]
    receipt = call("place_order", args)
    assert receipt["total_paise"] == 205800
    call("place_order", args, "CONFIRMATION_ALREADY_USED")
    call("cancel_order", {"order_id": receipt["order_id"]})
