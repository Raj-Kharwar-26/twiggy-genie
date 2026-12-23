from app.config import settings


def test_history_and_cart_switch(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(settings, "enable_eval_endpoint", True)

    def login():
        token = client.post("/api/eval/token", json=dict(
            city="Bengaluru", diet="veg", budget=500, allergens=["peanut"]
        )).json()["token"]
        client.headers["Authorization"] = "Bearer " + token

    assert client.get("/api/orders").status_code == 401
    login()
    menus = client.get("/api/restaurants/menus").json()
    assert menus and all(m["restaurant"]["city"] == "Bengaluru" for m in menus)
    cart = client.put("/api/cart", json={"expected_version": 0, "items": {"D0001": 1}})
    assert cart.status_code == 200
    for version, dish, status in [(0, "D0005", 409), (1, "D0002", 403)]:
        result = client.put("/api/cart", json={"expected_version": version, "items": {dish: 1}})
        assert result.status_code == status
        assert client.get("/api/cart").json() == cart.json()
    preview = client.post("/api/orders/preview", json={}).json()
    order = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}).json()
    history = client.get("/api/orders").json()
    assert len(history) == 1
    assert history[0]["order_id"] == order["order_id"]
    assert history[0]["items"] == preview["items"]
    assert history[0]["restaurant"] == preview["restaurant"]
    assert "confirmation_id" not in history[0]
    login()
    assert client.get("/api/orders").json() == []
