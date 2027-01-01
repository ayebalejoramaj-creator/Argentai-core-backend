import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest

from app.market_data.twelve_data_rates import TwelveDataExchangeRateProvider


def test_twelve_data_exchange_rate_is_timestamped_and_marked_reference_only():
    timestamp = int(datetime.now(UTC).timestamp())

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/exchange_rate"
        assert request.url.params["symbol"] == "USD/UGX"
        assert request.headers["Authorization"] == "apikey test-key"
        return httpx.Response(
            200,
            json={
                "symbol": "USD/UGX",
                "rate": "3700.25",
                "timestamp": timestamp,
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = TwelveDataExchangeRateProvider("test-key", client=client)
            return await provider.fetch_rate("usd", "ugx")

    rate = asyncio.run(run())
    assert rate.source_currency == "USD"
    assert rate.target_currency == "UGX"
    assert rate.rate == Decimal("3700.25")
    assert rate.observed_at == datetime.fromtimestamp(timestamp, UTC)
    assert rate.verified is True
    assert rate.risk_usable is False
    assert rate.source_name == "twelve_data"
    assert "api.twelvedata.com/exchange_rate" in rate.source_reference


def test_twelve_data_exchange_rate_rejects_provider_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "error",
                "code": 429,
                "message": "API credits exhausted",
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = TwelveDataExchangeRateProvider("test-key", client=client)
            await provider.fetch_rate("USD", "UGX")

    with pytest.raises(RuntimeError, match="exchange-rate error 429"):
        asyncio.run(run())


def test_twelve_data_exchange_rate_rejects_invalid_currency():
    provider = TwelveDataExchangeRateProvider("test-key")

    with pytest.raises(ValueError, match="three-letter"):
        asyncio.run(provider.fetch_rate("US", "UGX"))
