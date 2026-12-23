from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.main import app
from app.market_data.providers import MarketCandle


class FakeRegistry:
    def list_providers(self):
        return ["test-provider"]


class FakeIngestion:
    registry = FakeRegistry()

    async def collect_candles(
        self,
        *,
        provider_name,
        instrument,
        timeframe,
        start,
        end,
    ):
        now = datetime.now(UTC)
        candles = []
        for index in range(60):
            close = Decimal("1.1000") + Decimal(index) / Decimal("10000")
            candles.append(
                MarketCandle(
                    instrument=instrument,
                    timeframe=timeframe,
                    timestamp=now - timedelta(hours=60 - index),
                    open=close,
                    high=close + Decimal("0.0010"),
                    low=close - Decimal("0.0010"),
                    close=close,
                    source_reference=f"fake-candle-{index}",
                    provider_name=provider_name,
                )
            )
        return candles


def test_strategy_analysis_endpoint_requires_owner_authentication():
    with TestClient(app) as client:
        response = client.post("/api/v1/strategies/analyse", json={})

    assert response.status_code == 401


def test_strategy_analysis_endpoint_returns_proposals_without_execution(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        FakeIngestion,
    )
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-123")
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/strategies/analyse",
                json={
                    "provider_name": "test-provider",
                    "instrument": "EURUSD",
                    "timeframe": "1h",
                    "lookback_hours": 500,
                    "risk_policy": {
                        "account_currency": "USD",
                        "capital": "10000",
                        "risk_per_trade": "25",
                        "daily_loss_limit": "100",
                        "weekly_loss_limit": "300",
                        "max_open_trades": 2,
                        "minimum_reward_risk": "2",
                    },
                    "account_state": {
                        "daily_loss": "0",
                        "weekly_loss": "0",
                        "open_trades": 0,
                    },
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["candles_received"] == 60
    assert len(payload["evaluations"]) == 6
    assert all(item["market_regime"] for item in payload["evaluations"])
    assert all(item["market_regime_reason"] for item in payload["evaluations"])
    assert payload["account_state_source"] == (
        "REQUEST_SUPPLIED_NOT_LEDGER_VERIFIED"
    )
    assert payload["risk_per_unit_source"] == "NOT_CONFIGURED"
    assert payload["human_approval_required"] is True
    assert payload["trade_created"] is False
    assert payload["order_submitted"] is False
    assert payload["execution_enabled"] is False

    directional = [
        item for item in payload["evaluations"]
        if item["signal"] and item["signal"]["decision"] != "NO_TRADE"
    ]
    assert directional
    assert all(
        "UNVERIFIED_EVIDENCE" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )
    assert all(
        "INVALID_RISK_INPUT" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )


def test_strategy_analysis_endpoint_uses_configured_risk_resolver(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        FakeIngestion,
    )
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-123")
    )
    previous_resolver = getattr(app.state, "risk_per_unit_resolver", None)
    app.state.risk_per_unit_resolver = lambda signal: Decimal("2")

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/strategies/analyse",
                json={
                    "provider_name": "test-provider",
                    "instrument": "EURUSD",
                    "timeframe": "1h",
                    "risk_policy": {
                        "account_currency": "USD",
                        "capital": "10000",
                        "risk_per_trade": "25",
                        "daily_loss_limit": "100",
                        "weekly_loss_limit": "300",
                        "max_open_trades": 2,
                        "minimum_reward_risk": "2",
                    },
                },
            )
    finally:
        app.dependency_overrides.clear()
        if previous_resolver is None:
            delattr(app.state, "risk_per_unit_resolver")
        else:
            app.state.risk_per_unit_resolver = previous_resolver

    assert response.status_code == 200
    payload = response.json()
    assert payload["risk_per_unit_source"] == "APP_CONFIGURED_RESOLVER_NOT_INDEPENDENTLY_VERIFIED"
    directional = [
        item for item in payload["evaluations"]
        if item["signal"] and item["signal"]["decision"] != "NO_TRADE"
    ]
    assert directional
    assert all(
        "INVALID_RISK_INPUT" not in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )
    assert all(
        "UNVERIFIED_EVIDENCE" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )
    assert payload["trade_created"] is False
    assert payload["order_submitted"] is False
    assert payload["execution_enabled"] is False
