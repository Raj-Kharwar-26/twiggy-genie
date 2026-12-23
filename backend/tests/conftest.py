import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.db import engine, get_session
from app.main import app


@pytest.fixture(autouse=True)
def offline_model(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "local")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(settings, "enable_eval_endpoint", False)
    with engine.connect() as connection:
        transaction = connection.begin()

        def session():
            with Session(connection, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_session] = session
        try:
            with TestClient(app) as client:
                yield client, connection
        finally:
            app.dependency_overrides.pop(get_session)
            transaction.rollback()


