import pytest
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
                "environment": "DEMO",
                "period": "MONTHLY",
                "effective_from": "2027-01-01T00:00:00Z",
            },
        )

        assert response.status_code == 201
        goal = response.json()["goal"]
        assert goal["target_amount"] == "125000.00000000"
        assert goal["opening_capital"] == "500000.00000000"
        assert goal["target_rate"] == "0.25000000"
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
                "environment": "DEMO",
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
                "environment": "DEMO",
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
                "environment": "DEMO",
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
                "environment": "DEMO",
                "occurred_at": "2027-01-20T12:00:00Z",
            },
        )
        assert withdrawal_response.status_code == 201

        trade_response = client.post(
            "/api/v1/journal/trades",
            json={
                "instrument": "EURUSD",
                "market": "FX",
                "timeframe": "1h",
                "strategy_name": "test_strategy",
                "strategy_version": "1",
                "environment": "DEMO",
                "side": "LONG",
                "status": "CLOSED",
                "entry_price": "1.10",
                "exit_price": "1.12",
                "position_size": "1",
                "realized_pnl": "130000",
                "pnl_currency": "UGX",
                "approval_status": "NOT_REQUIRED",
                "opened_at": "2027-01-05T10:00:00Z",
                "closed_at": "2027-01-06T10:00:00Z",
            },
        )
        assert trade_response.status_code == 201

        # Other-environment results and deposits must not enter this goal.
        live_trade = client.post(
            "/api/v1/journal/trades",
            json={
                "instrument": "EURUSD",
                "market": "FX",
                "timeframe": "1h",
                "strategy_name": "test_strategy",
                "strategy_version": "1",
                "environment": "LIVE",
                "side": "LONG",
                "status": "CLOSED",
                "entry_price": "1.10",
                "exit_price": "1.20",
                "position_size": "1",
                "realized_pnl": "999999",
                "pnl_currency": "UGX",
                "approval_status": "NOT_REQUIRED",
                "opened_at": "2027-01-05T10:00:00Z",
                "closed_at": "2027-01-06T10:00:00Z",
            },
        )
        assert live_trade.status_code == 201
        live_deposit = client.post(
            "/api/v1/goals/capital-movements",
            json={
                "movement_type": "DEPOSIT",
                "amount": "900000",
                "currency": "UGX",
                "environment": "LIVE",
                "occurred_at": "2027-01-10T12:00:00Z",
            },
        )
        assert live_deposit.status_code == 201

        evaluation_response = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": "2027-01-01T00:00:00Z",
                "period_end": "2027-02-01T00:00:00Z",
            },
        )
        assert evaluation_response.status_code == 201
        evaluation = evaluation_response.json()["evaluation"]
        assert evaluation["target_met"] is True
        assert evaluation["deposits"] == "20000.00000000"
        assert evaluation["profit_withdrawals"] == "30000.00000000"
        assert evaluation["capital_withdrawals"] == "0E-8"
        assert evaluation["closing_capital"] == "620000.00000000"
        assert evaluation["realized_pnl_source"] == "CLOSED_JOURNAL_TRADES"
        assert evaluation["realized_pnl"] == "130000.00000000"
        assert evaluation["environment"] == "DEMO"

        duplicate = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": "2027-01-01T00:00:00Z",
                "period_end": "2027-02-01T00:00:00Z",
            },
        )
        assert duplicate.status_code == 409
    finally:
        _cleanup(client, engine)



def test_goal_evaluation_fails_closed_for_incomplete_closed_trade_pnl():
    client, engine = _client_and_engine()
    try:
        goal_response = client.post(
            "/api/v1/goals",
            json={
                "target_amount": "1000",
                "currency": "UGX",
                "environment": "DEMO",
                "period": "MONTHLY",
                "effective_from": "2027-01-01T00:00:00Z",
            },
        )
        assert goal_response.status_code == 201
        goal_id = goal_response.json()["goal"]["id"]

        trade_response = client.post(
            "/api/v1/journal/trades",
            json={
                "instrument": "EURUSD",
                "market": "FX",
                "timeframe": "1h",
                "strategy_name": "test_strategy",
                "strategy_version": "1",
                "environment": "DEMO",
                "side": "LONG",
                "status": "CLOSED",
                "entry_price": "1.10",
                "exit_price": "1.11",
                "position_size": "1",
                "approval_status": "NOT_REQUIRED",
                "opened_at": "2027-01-05T10:00:00Z",
                "closed_at": "2027-01-06T10:00:00Z",
            },
        )
        assert trade_response.status_code == 201

        evaluation = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": "2027-01-01T00:00:00Z",
                "period_end": "2027-02-01T00:00:00Z",
                "opening_capital": "5000",
            },
        )
        assert evaluation.status_code == 409
        assert "incomplete P&L or currency" in evaluation.json()["detail"]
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


@pytest.mark.parametrize(
    ("period", "period_start", "period_end"),
    [
        ("DAILY", "2027-01-01T12:00:00Z", "2027-01-02T12:00:00Z"),
        ("WEEKLY", "2027-01-05T00:00:00Z", "2027-01-12T00:00:00Z"),
        ("MONTHLY", "2027-01-02T00:00:00Z", "2027-02-02T00:00:00Z"),
        ("YEARLY", "2027-01-02T00:00:00Z", "2028-01-02T00:00:00Z"),
    ],
)
def test_goal_evaluation_rejects_non_calendar_utc_windows(
    period,
    period_start,
    period_end,
):
    client, engine = _client_and_engine()
    try:
        goal_response = client.post(
            "/api/v1/goals",
            json={
                "target_amount": "1000",
                "currency": "UGX",
                "environment": "DEMO",
                "period": period,
                "effective_from": "2027-01-01T00:00:00Z",
            },
        )
        assert goal_response.status_code == 201
        goal_id = goal_response.json()["goal"]["id"]

        response = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": period_start,
                "period_end": period_end,
                "opening_capital": "5000",
            },
        )
        assert response.status_code == 422
    finally:
        _cleanup(client, engine)


def test_goal_evaluation_normalizes_equivalent_timezone_offsets_to_utc():
    client, engine = _client_and_engine()
    try:
        goal_response = client.post(
            "/api/v1/goals",
            json={
                "target_amount": "1000",
                "currency": "UGX",
                "environment": "DEMO",
                "period": "MONTHLY",
                "effective_from": "2027-01-01T00:00:00Z",
            },
        )
        assert goal_response.status_code == 201
        goal_id = goal_response.json()["goal"]["id"]

        response = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": "2026-12-31T21:00:00-03:00",
                "period_end": "2027-02-01T00:00:00Z",
                "opening_capital": "5000",
            },
        )
        assert response.status_code == 201
        evaluation = response.json()["evaluation"]
        assert evaluation["period_start"] == "2027-01-01T00:00:00+00:00"
        assert evaluation["period_end"] == "2027-02-01T00:00:00+00:00"
    finally:
        _cleanup(client, engine)


def test_goal_evaluation_requires_complete_period_inside_goal_effective_window():
    client, engine = _client_and_engine()
    try:
        goal_response = client.post(
            "/api/v1/goals",
            json={
                "target_amount": "1000",
                "currency": "UGX",
                "environment": "DEMO",
                "period": "MONTHLY",
                "effective_from": "2027-01-15T00:00:00Z",
            },
        )
        assert goal_response.status_code == 201
        goal_id = goal_response.json()["goal"]["id"]

        partial = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": "2027-01-01T00:00:00Z",
                "period_end": "2027-02-01T00:00:00Z",
                "opening_capital": "5000",
            },
        )
        assert partial.status_code == 409

        complete = client.post(
            f"/api/v1/goals/{goal_id}/evaluations",
            json={
                "period_start": "2027-02-01T00:00:00Z",
                "period_end": "2027-03-01T00:00:00Z",
                "opening_capital": "5000",
            },
        )
        assert complete.status_code == 201
    finally:
        _cleanup(client, engine)
