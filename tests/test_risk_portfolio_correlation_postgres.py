import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.market_data.providers import MarketCandle
from app.market_data.storage import MarketDataStorageService
from app.risk.portfolio_correlation import calculate_persisted_pairwise_correlations


@pytest.fixture
def market_db_session():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        pytest.fail("DATABASE_URL is required for PostgreSQL integration tests.")

    engine = create_engine(database_url, pool_pre_ping=True)
    with engine.begin() as connection:
        connection.execute(
            text("TRUNCATE TABLE market_data_records RESTART IDENTITY CASCADE")
        )

    with Session(engine) as session:
        yield session
        session.rollback()

    with engine.begin() as connection:
        connection.execute(
            text("TRUNCATE TABLE market_data_records RESTART IDENTITY CASCADE")
        )
    engine.dispose()


def test_persisted_candles_flow_through_history_into_pairwise_correlation(
    market_db_session,
):
    start = datetime(2026, 12, 24, 10, tzinfo=UTC)
    closes = [Decimal("100"), Decimal("110"), Decimal("99"), Decimal("108.9")]
    candles = []
    for instrument, multiplier in (("EURUSD", Decimal("1")), ("GBPUSD", Decimal("2"))):
        for index, close in enumerate(closes):
            timestamp = start + timedelta(hours=index)
            price = close * multiplier
            candles.append(
                MarketCandle(
                    instrument=instrument,
                    timeframe="1h",
                    timestamp=timestamp,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    received_at=timestamp + timedelta(minutes=1),
                    source_reference=f"test:{instrument}:{index}",
                    provider_name="integration_feed",
                )
            )

    storage = MarketDataStorageService(market_db_session)
    assert storage.save_candles("integration_feed", candles) == 8
    market_db_session.commit()

    report = calculate_persisted_pairwise_correlations(
        market_db_session,
        instruments=["EURUSD", "GBPUSD"],
        provider_name="integration_feed",
        timeframe="1h",
        start=start,
        end=start + timedelta(hours=3),
        minimum_observations=3,
        as_of=start + timedelta(hours=4),
    )

    assert len(report.correlations) == 1
    correlation = report.correlations[0]
    assert correlation.status == "CALCULATED"
    assert correlation.aligned_returns == 3
    assert correlation.correlation == Decimal("1")
    assert [item.candle_count for item in report.history_quality] == [4, 4]
    assert report.history_quality[0].observation_age == timedelta(hours=1)
    assert report.history_quality[0].receipt_age == timedelta(minutes=59)
