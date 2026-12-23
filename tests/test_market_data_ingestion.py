import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.market_data.ingestion import MarketDataIngestionService
from app.market_data.providers import MarketCandle, MarketDataProviderAdapter
from app.market_data.registry import MarketDataProviderRegistry
from app.market_data.validation import MarketDataValidationError


class StubMarketProvider(MarketDataProviderAdapter):
    provider_name = "TEST_FEED"

    def __init__(self, candles):
        self.candles = candles

    async def fetch_candles(
        self,
        instrument,
        timeframe,
        start,
        end,
    ):
        return self.candles

    async def fetch_quote(self, instrument):
        return None


def make_candle(timestamp):
    return MarketCandle(
        instrument="EURUSD",
        timeframe="1h",
        timestamp=timestamp,
        open=Decimal("1.1000"),
        high=Decimal("1.1050"),
        low=Decimal("1.0950"),
        close=Decimal("1.1020"),
    )


def make_service(candles):
    registry = MarketDataProviderRegistry()
    registry.register(StubMarketProvider(candles))
    return MarketDataIngestionService(registry)


def test_ingestion_attaches_registered_provider_identity():
    timestamp = datetime(2026, 12, 22, 10, tzinfo=UTC)
    service = make_service([make_candle(timestamp)])

    result = asyncio.run(
        service.collect_candles(
            provider_name="test_feed",
            instrument="EURUSD",
            timeframe="1h",
            start=datetime(2026, 12, 22, 9, tzinfo=UTC),
            end=datetime(2026, 12, 22, 11, tzinfo=UTC),
        )
    )

    assert len(result) == 1
    assert result[0].provider_name == "test_feed"


def test_ingestion_rejects_candle_outside_requested_range():
    timestamp = datetime(2026, 12, 22, 12, tzinfo=UTC)
    service = make_service([make_candle(timestamp)])

    with pytest.raises(
        MarketDataValidationError,
        match="outside the requested time range",
    ):
        asyncio.run(
            service.collect_candles(
                provider_name="test_feed",
                instrument="EURUSD",
                timeframe="1h",
                start=datetime(2026, 12, 22, 9, tzinfo=UTC),
                end=datetime(2026, 12, 22, 11, tzinfo=UTC),
            )
        )


def test_ingestion_rejects_unregistered_provider():
    service = MarketDataIngestionService(MarketDataProviderRegistry())

    with pytest.raises(KeyError, match="not registered"):
        asyncio.run(
            service.collect_candles(
                provider_name="unknown",
                instrument="EURUSD",
                timeframe="1h",
                start=datetime(2026, 12, 22, 9, tzinfo=UTC),
                end=datetime(2026, 12, 22, 11, tzinfo=UTC),
            )
        )


def test_ingestion_sorts_validated_candles():
    first = datetime(2026, 12, 22, 9, tzinfo=UTC)
    second = datetime(2026, 12, 22, 10, tzinfo=UTC)
    service = make_service([make_candle(second), make_candle(first)])

    result = asyncio.run(
        service.collect_candles(
            provider_name="test_feed",
            instrument="EURUSD",
            timeframe="1h",
            start=datetime(2026, 12, 22, 8, tzinfo=UTC),
            end=datetime(2026, 12, 22, 11, tzinfo=UTC),
        )
    )

    assert [item.timestamp for item in result] == [first, second]


def test_ingestion_rejects_candle_for_different_instrument():
    timestamp = datetime(2026, 12, 22, 10, tzinfo=UTC)
    candle = make_candle(timestamp)
    candle = MarketCandle(
        instrument="GBPUSD",
        timeframe=candle.timeframe,
        timestamp=candle.timestamp,
        open=candle.open,
        high=candle.high,
        low=candle.low,
        close=candle.close,
    )
    service = make_service([candle])

    with pytest.raises(
        MarketDataValidationError,
        match="different instrument",
    ):
        asyncio.run(
            service.collect_candles(
                provider_name="test_feed",
                instrument="EURUSD",
                timeframe="1h",
                start=datetime(2026, 12, 22, 9, tzinfo=UTC),
                end=datetime(2026, 12, 22, 11, tzinfo=UTC),
            )
        )


def test_ingestion_rejects_candle_for_different_timeframe():
    timestamp = datetime(2026, 12, 22, 10, tzinfo=UTC)
    candle = make_candle(timestamp)
    candle = MarketCandle(
        instrument=candle.instrument,
        timeframe="4h",
        timestamp=candle.timestamp,
        open=candle.open,
        high=candle.high,
        low=candle.low,
        close=candle.close,
    )
    service = make_service([candle])

    with pytest.raises(
        MarketDataValidationError,
        match="different timeframe",
    ):
        asyncio.run(
            service.collect_candles(
                provider_name="test_feed",
                instrument="EURUSD",
                timeframe="1h",
                start=datetime(2026, 12, 22, 9, tzinfo=UTC),
                end=datetime(2026, 12, 22, 11, tzinfo=UTC),
            )
        )
