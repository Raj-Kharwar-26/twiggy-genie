from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from app.config import settings
from app.models import AccessToken, User
from app.security import hash_token


def bearer(response):
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_evaluation(api, monkeypatch):
    client, db = api
    payload = dict(city="Mumbai", diet="veg", allergens=["peanuts"], budget=500.25)
    path = "/api/eval/token"
    assert client.post(path, json=payload).status_code == 404
    monkeypatch.setattr(settings, "enable_eval_endpoint", True)
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.post(path, json={**payload, "user_id": "x"}).status_code == 422
    first, second = [client.post(path, json=payload) for _ in range(2)]
    assert first.status_code == second.status_code == 201
    assert set(first.json()) == {"token"}
    a, b = bearer(first), bearer(second)
    profile = client.get("/api/me", headers=a).json()
    assert profile["allergens"] == ["peanut"]
    assert profile["default_budget_paise"] == 50025
    assert profile["user_id"] != client.get("/api/me", headers=b).json()["user_id"]
    assert client.post("/api/auth/logout", headers=a).status_code == 204
    assert client.get("/api/me", headers=a).status_code == 401
    assert client.get("/api/me", headers=b).status_code == 200
    db.execute(AccessToken.__table__.update().where(
        AccessToken.token_hash == hash_token(second.json()["token"])
    ).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    assert client.get("/api/me", headers=b).status_code == 401


def test_accounts(api):
    client, db = api
    credentials = dict(email=f"{uuid4().hex}@example.com", password="Sample password 1!")
    profile = dict(display_name="Raj", city="Mumbai", address="Sample Street",
                   latitude=19.1, longitude=72.9, budget=500, diet="veg", allergens=[])
    signup = "/api/auth/signup"
    login = "/api/auth/login"
    patch = "/api/me/profile"
    assert client.post(signup, json={**credentials, "profile": {}}).status_code == 422
    created = client.post(signup, json={**credentials, "profile": profile})
    assert created.status_code == 201
    assert set(created.json()) == {"token", "expires_at"}
    stored = db.scalar(select(User.password_hash).where(User.email == credentials["email"]))
    assert stored.startswith("$argon2id$")
    upper = {**credentials, "email": credentials["email"].upper()}
    assert client.post(signup, json={**upper, "profile": profile}).status_code == 409
    wrong = client.post(login, json={**credentials, "password": "wrong"})
    unknown = client.post(login, json={**credentials, "email": f"{uuid4().hex}@example.com"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    a = bearer(created)
    other = client.post(signup, json={**credentials, "email": f"{uuid4().hex}@example.com", "profile": profile})
    b = bearer(other)
    original = client.get("/api/me", headers=b).json()
    assert client.patch(patch, json={"budget": 100}).status_code == 401
    for bad in [{}, {"user_id": original["user_id"]}, {"diet": None}, {"allergens": None},
                {"latitude": 91}, {"budget": -1}, {"budget": 0.001}, {"allergens": ["unknown"]}]:
        assert client.patch(patch, headers=a, json=bad).status_code == 422
    changes = dict(budget=375.25, diet="jain", allergens=["tree nuts"], address="New Street")
    updated = client.patch(patch, headers=a, json=changes)
    assert updated.status_code == 200
    data = updated.json()
    assert data["default_budget_paise"] == 37525 and data["profile_version"] == 2
    assert data["allergens"] == ["tree_nut"] and data["diet"] == "jain"
    assert data["address"] == "New Street" and data["display_name"] == "Raj"
    assert client.patch(patch, headers=a, json=changes).json() == data
    assert client.get("/api/me", headers=b).json() == original
    assert client.post("/api/auth/logout", headers=a).status_code == 204
    assert client.patch(patch, headers=a, json=changes).status_code == 401
    fresh = client.post(login, json=upper)
    assert fresh.status_code == 200 and bearer(fresh) != a
    assert client.get("/api/me", headers=bearer(fresh)).json() == data
