from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.base import Base
from app.db.session import get_db
from app.main import app


def _client():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-account-test")
    )
    return TestClient(app), engine


def _close(client, engine):
    client.close()
    app.dependency_overrides.clear()
    engine.dispose()


def test_account_settings_default_is_not_persisted():
    client, engine = _client()
    try:
        response = client.get("/api/v1/account/settings")
    finally:
        _close(client, engine)
    assert response.status_code == 200
    data = response.json()
    assert data["capital"] == "500000"
    assert data["saved"] is False
    assert data["risk_policy"]["risk_per_trade"] == "1250"
    assert data["risk_policy"]["daily_loss_limit"] == "5000"
    assert data["risk_policy"]["weekly_loss_limit"] == "15000"


def test_account_capital_save_persists_and_scales_risk_policy():
    client, engine = _client()
    try:
        saved = client.put("/api/v1/account/settings", json={"capital": "1000000"})
        loaded = client.get("/api/v1/account/settings")
    finally:
        _close(client, engine)
    assert saved.status_code == 200
    assert loaded.status_code == 200
    data = loaded.json()
    assert Decimal(data["capital"]) == Decimal("1000000")
    assert data["saved"] is True
    assert Decimal(data["risk_policy"]["risk_per_trade"]) == Decimal("2500")
    assert Decimal(data["risk_policy"]["daily_loss_limit"]) == Decimal("10000")
    assert Decimal(data["risk_policy"]["weekly_loss_limit"]) == Decimal("30000")
    assert data["risk_policy"]["max_open_trades"] == 2
    assert data["risk_policy"]["minimum_reward_risk"] == "2"
    assert data["risk_policy"]["human_approval_required"] is True
    assert data["risk_policy"]["live_trading_enabled"] is False


def test_account_capital_rejects_zero_or_negative_values():
    client, engine = _client()
    try:
        zero = client.put("/api/v1/account/settings", json={"capital": "0"})
        negative = client.put("/api/v1/account/settings", json={"capital": "-1"})
    finally:
        _close(client, engine)
    assert zero.status_code == 422
    assert negative.status_code == 422
