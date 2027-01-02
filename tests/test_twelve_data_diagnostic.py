from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.main import app
from app.market_data.providers import MarketCandle


class FakeRegistry:
    def list_providers(self):
        return ["twelve_data"]


class FakeIngestion:
    registry = FakeRegistry()

    async def collect_candles(
        self,
        provider_name,
        instrument,
        timeframe,
        start,
        end,
    ):
        return [
            MarketCandle(
                instrument=instrument,
                timeframe=timeframe,
                timestamp=datetime(2026, 12, 31, 10, 0, tzinfo=UTC),
                open=Decimal("1.0800"),
                high=Decimal("1.0850"),
                low=Decimal("1.0780"),
                close=Decimal("1.0830"),
                provider_name="twelve_data",
            )
        ]


class FailingIngestion(FakeIngestion):
    async def collect_candles(
        self,
        provider_name,
        instrument,
        timeframe,
        start,
        end,
    ):
        raise RuntimeError("Private provider response must not be exposed.")


def test_twelve_data_diagnostic_requires_owner_authentication():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/diagnostics/market-data/twelve-data"
        )

    assert response.status_code == 401


def test_twelve_data_diagnostic_returns_read_only_connection_result(
    monkeypatch,
):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        lambda: FakeIngestion(),
    )
    app.dependency_overrides[require_argentai_owner] = lambda: (
        AuthenticatedUser(id="configured-owner")
    )

    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/diagnostics/market-data/twelve-data"
            )
    finally:
        app.dependency_overrides.pop(require_argentai_owner, None)

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "connected"
    assert payload["provider"] == "twelve_data"
    assert payload["read_only"] is True
    assert payload["returned_candles"] == 1
    assert payload["latest_candle_at"] == "2026-12-31T10:00:00+00:00"


def test_twelve_data_diagnostic_hides_provider_error_details(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        lambda: FailingIngestion(),
    )
    app.dependency_overrides[require_argentai_owner] = lambda: (
        AuthenticatedUser(id="configured-owner")
    )

    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/diagnostics/market-data/twelve-data"
            )
    finally:
        app.dependency_overrides.pop(require_argentai_owner, None)

    assert response.status_code == 502
    assert "Private provider response" not in response.text
    assert response.json()["detail"]["error_type"] == "RuntimeError"
