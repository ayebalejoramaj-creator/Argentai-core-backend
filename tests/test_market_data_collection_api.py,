
from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient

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
                timestamp=datetime(
                    2026, 12, 14, 10, 0, tzinfo=UTC
                ),
                open=Decimal("1.0800"),
                high=Decimal("1.0850"),
                low=Decimal("1.0780"),
                close=Decimal("1.0830"),
                source_reference="https://example.com/candle",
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
        raise RuntimeError("Provider request failed.")


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, returned_id=1):
        self.returned_id = returned_id
        self.committed = False
        self.rolled_back = False
        self.closed = False
        self.flush_count = 0

    def execute(self, statement):
        return FakeResult(self.returned_id)

    def flush(self):
        self.flush_count += 1

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def configure_collection_test(monkeypatch, ingestion, session):
    monkeypatch.setenv(
        "MARKET_DATA_DIAGNOSTIC_TOKEN",
        "test-secret",
    )
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        lambda: ingestion,
    )
    monkeypatch.setattr(
        "app.main.get_session_factory",
        lambda: lambda: session,
    )


def test_collection_endpoint_persists_candles(monkeypatch):
    session = FakeSession()
    configure_collection_test(
        monkeypatch,
        FakeIngestion(),
        session,
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/market-data/collect",
            headers={
                "X-Argentai-Diagnostic-Key": "test-secret"
            },
            json={
                "provider_name": "twelve_data",
                "instrument": "EUR/USD",
                "timeframe": "1h",
                "lookback_hours": 24,
            },
        )

    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert response.json()["saved_observations"] == 1
    assert response.json()["storage"] == "postgresql"
    assert session.flush_count == 1
    assert session.committed is True
    assert session.rolled_back is False
    assert session.closed is True


def test_collection_endpoint_rolls_back_on_provider_failure(
    monkeypatch,
):
    session = FakeSession()
    configure_collection_test(
        monkeypatch,
        FailingIngestion(),
        session,
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/market-data/collect",
            headers={
                "X-Argentai-Diagnostic-Key": "test-secret"
            },
            json={
                "provider_name": "twelve_data",
                "instrument": "EUR/USD",
                "timeframe": "1h",
                "lookback_hours": 24,
            },
        )

    assert response.status_code == 502
    assert session.committed is False
    assert session.rolled_back is True
    assert session.closed is True
