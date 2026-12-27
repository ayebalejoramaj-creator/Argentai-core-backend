from datetime import UTC, datetime, timedelta
from decimal import Decimal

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
from app.market_data.models import MarketDataRecord, MarketDataType


@pytest.fixture
def chart_client():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="owner-test",
        email="owner@example.test",
    )
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    engine.dispose()


def test_chart_endpoints_render_only_stored_market_observations(chart_client):
    client, factory = chart_client
    now = datetime.now(UTC)
    with factory() as session:
        for index in range(10):
            base = Decimal("1.10000") + Decimal(index) / Decimal("10000")
            session.add(
                MarketDataRecord(
                    provider="test-feed",
                    instrument="EUR/USD",
                    data_type=MarketDataType.CANDLE,
                    timeframe="1h",
                    recorded_at=now - timedelta(hours=10-index),
                    received_at=now,
                    open_price=base,
                    high_price=base + Decimal("0.00100"),
                    low_price=base - Decimal("0.00100"),
                    close_price=base + Decimal("0.00050"),
                    source_reference=f"test:{index}",
                )
            )
        session.commit()

    data = client.get("/api/v1/assistant/chart?instrument=EUR/USD&timeframe=1h")
    assert data.status_code == 200
    payload = data.json()
    assert payload["chart_type"] == "candlestick"
    assert payload["data_classification"] == (
        "STORED_MARKET_OBSERVATIONS_NOT_GUARANTEED_LIVE"
    )
    assert payload["count"] == 10
    assert payload["points"][0]["provider"] == "test-feed"
    assert payload["points"][-1]["source_reference"] == "test:9"

    image = client.get(
        "/api/v1/assistant/chart.svg?instrument=EUR/USD&timeframe=1h"
    )
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in image.text
    assert "test-feed" in image.text


def test_chart_endpoint_does_not_invent_missing_market_data(chart_client):
    client, _ = chart_client
    response = client.get("/api/v1/assistant/chart?instrument=GBP/USD")
    assert response.status_code == 404
