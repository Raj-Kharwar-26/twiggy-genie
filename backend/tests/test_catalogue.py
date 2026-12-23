import json

import pytest
from sqlalchemy import text

from app.config import settings
from app.import_catalogue import SOURCE, load, save


def test_import(api, tmp_path):
    _, db = api
    snapshot = load(SOURCE)
    query = text("""
        SELECT r.source_id, r.id, d.source_id, d.id, d.price_paise, d.spice_level
        FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id ORDER BY d.source_id
    """)
    before = db.execute(query).all()
    assert len(before) == 3000 and len({r[0] for r in before}) == 120
    for row, dish in zip(before, sorted(snapshot[1], key=lambda d: d.id)):
        assert (row[0], row[2], row[4], row[5]) == (
            dish.restaurant_id, dish.id, dish.price * 100, dish.spice_level)
    save(db, *snapshot)
    assert db.execute(query).all() == before
    for name in ("restaurants.json", "dishes.json"):
        (tmp_path / name).write_bytes((SOURCE / name).read_bytes())
    data = json.loads((tmp_path / "dishes.json").read_bytes())
    data[0]["allergens"] = None
    (tmp_path / "dishes.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="allergens"):
        load(tmp_path)


def test_catalogue(api, monkeypatch):
    client, db = api
    monkeypatch.setattr(settings, "enable_eval_endpoint", True)
    url = "/api/restaurants"
    assert client.get(url).status_code == 401
    assert client.get(url + "/R001/menu").status_code == 401

    def login(**kwargs):
        profile = dict(city="Bengaluru", diet="nonveg", budget=10000, allergens=[])
        token = client.post("/api/eval/token", json={**profile, **kwargs}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token

    login()
    for args in ({"limit": 51}, {"cursor": "R999"}, {"user_id": "x"}, {"max_price": -1}):
        assert client.get(url, params=args).status_code == 422
    assert client.get(url + "/R999/menu").status_code == 404
    assert client.get(url + "/bad/menu").status_code == 422
    first = client.get(url).json()
    assert len(first["restaurants"]) == 10
    second = client.get(url, params={"cursor": first["next_cursor"]}).json()
    assert "next_cursor" not in second
    venues = first["restaurants"] + second["restaurants"]
    assert venues == sorted(venues, key=lambda r: (-r["rating"], r["restaurant_id"]))
    assert len({v["restaurant_id"] for v in venues}) == len(venues)
    assert all(v["city"] == "Bengaluru" and v["is_open"] for v in venues)
    assert client.get(url, params={"max_eta_minutes": 1}).json()["restaurants"] == []
    assert client.get(url, params={"max_price": 0}).json()["restaurants"] == []
    results = client.get(url, params=dict(query="Mysore Masala Dosa", cuisine="South Indian",
        max_price=343, veg_only=True, min_rating=4.7)).json()["restaurants"]
    assert any(r["match"]["dish_id"] == "D0001" for r in results)
    for v in venues:
        menu = client.get(url + "/" + v["restaurant_id"] + "/menu").json()
        assert len(menu["items"]) == 25
        assert v["match"] == min(menu["items"], key=lambda d: (d["prep_minutes"], d["dish_id"]))
        assert v["match"]["eta_minutes"] == v["travel_minutes"] + v["match"]["prep_minutes"]
        assert "description" not in menu["restaurant"]
    closed = 0
    for city in ("Bengaluru", "Chennai", "Delhi", "Mumbai", "Hyderabad", "Pune"):
        rows = client.get(url, params=dict(city=city, open_now=False, limit=50)).json()["restaurants"]
        assert len(rows) == 20
        for v in rows:
            if not v["is_open"]:
                closed += 1
                items = client.get(url + "/" + v["restaurant_id"] + "/menu").json()["items"]
                assert all(not d["eligible"] and "RESTAURANT_CLOSED" in d["reasons"] for d in items)
    assert closed == 9
    login(diet="jain", allergens=["dairy"], budget=500)
    filtered = client.get(url).json()["restaurants"]
    assert filtered
    for v in filtered:
        d = v["match"]
        assert d["veg_type"] == "veg" and d["jain_friendly"] and d["eligible"]
        assert "dairy" not in d["allergens"] and d["price_paise"] <= 50000
    db.execute(text("UPDATE dishes SET allergen_status='UNKNOWN' WHERE source_id='D0001'"))
    blocked = client.get(url + "/R001/menu").json()["items"][0]
    assert not blocked["eligible"] and "ALLERGEN_DATA_UNKNOWN" in blocked["reasons"]
