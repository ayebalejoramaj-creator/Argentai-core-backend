from datetime import UTC, datetime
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


def _client_and_engine():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="owner-test",
        email="owner@example.test",
    )
    return TestClient(app), engine


def _cleanup(client, engine):
    client.close()
    engine.dispose()
    app.dependency_overrides.clear()


def test_goal_api_creates_growth_goal_and_calculates_monetary_target():
    client, engine = _client_and_engine()
    try:
        response = client.post(
            "/api/v1/goals",
            json={
                "opening_capital": "500000",
                "target_rate": "0.25",
                "currency": "UGX",
                "period": "MONTHLY",
                "effective_from": "2027-01-01T00:00:00Z",
            },
        )

        assert response.status_code == 201
        goal = response.json()["goal"]
        assert goal["target_amount"] == "125000.00000000"
        assert goal["opening_capital"] == "500000"
        assert goal["target_rate"] == "0.25"
        assert goal["is_active"] is True
    finally:
        _cleanup(client, engine)


def test_goal_api_rejects_incomplete_growth_basis():
    client, engine = _client_and_engine()
    try:
        response = client.post(
            "/api/v1/goals",
            json={
                "opening_capital": "500000",
                "currency": "UGX",
                "period": "MONTHLY",
                "effective_from": "2027-01-01T00:00:00Z",
            },
        )

        assert response.status_code == 422
    finally:
        _cleanup(client, engine)


def test_capital_ledger_and_evaluation_keep_deposits_separate_from_profit():
    client, engine = _client_and_engine()
    try:
        goal_response = client.post(
            "/api/v1/goals",
            json={
                "opening_capital": "500000",
                "target_rate": "0.25",
                "currency": "UGX",
                "period": "MONTHLY",
                "effective_from": "2027-01-01T00:00:00Z",
            },
        )
        assert goal_response.status_code == 201
        goal_id = goal_response.json()["goal"]["id"]

        movement_response = client.post(
            "/api/v1/goals/capital-movements",
            json={
                "movement_type": "DEPOSIT",
                "amount": "20000",
                "currency": "UGX",
                "occurred_at": "2027-01-10T12:00:00Z",
                "reference": "initial top-up",
            },
        )
        assert movement_response.status_code == 201

        withdrawal_response = client.post(
            "/api/v1/goals/capital-movements",
            json={
                "movement_type": "PROFIT_WITHDRAWAL",
                "amount": "30000",
                "currency": "UGX",
                "occurred_at": "2027-01-20T12:00:00Z",
            },
        )
        assert withdrawal_response.status_code == 201

        evaluation_response = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": "2027-01-01T00:00:00Z",
                "period_end": "2027-02-01T00:00:00Z",
                "realized_pnl": "130000",
            },
        )
        assert evaluation_response.status_code == 201
        evaluation = evaluation_response.json()["evaluation"]
        assert evaluation["target_met"] is True
        assert evaluation["deposits"] == "20000.00000000"
        assert evaluation["profit_withdrawals"] == "30000.00000000"
        assert evaluation["capital_withdrawals"] == "0E-8"
        assert evaluation["closing_capital"] == "620000.00000000"
        assert evaluation["realized_pnl_source"] == "OWNER_REPORTED_NOT_TRADE_AGGREGATED"

        duplicate = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": "2027-01-01T00:00:00Z",
                "period_end": "2027-02-01T00:00:00Z",
                "realized_pnl": "130000",
            },
        )
        assert duplicate.status_code == 409
    finally:
        _cleanup(client, engine)


def test_goal_api_requires_owner_authentication():
    client, engine = _client_and_engine()
    try:
        app.dependency_overrides.pop(require_argentai_owner)
        response = client.get("/api/v1/goals")
        assert response.status_code == 401
    finally:
        _cleanup(client, engine)
