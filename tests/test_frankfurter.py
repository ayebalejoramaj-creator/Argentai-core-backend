
import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from app.market_data.frankfurter import FrankfurterReferenceRateProvider


def test_parse_rates_returns_dated_reference_rates():
    provider = FrankfurterReferenceRateProvider()

    rates = provider._parse_rates(
        [
            {
                "base": "EUR",
                "quote": "USD",
                "rate": 1.08,
                "date": "2026-12-11",
            },
        ]
    )

    assert len(rates) == 1
    assert rates[0].base == "EUR"
    assert rates[0].quote == "USD"
    assert rates[0].rate == Decimal("1.08")
    assert rates[0].rate_date == date(2026, 12, 11)
    assert rates[0].provider_name == "frankfurter"
    assert rates[0].received_at.tzinfo is not None
    assert "frankfurter.dev" in rates[0].source_reference


def test_parse_rates_sorts_results():
    provider = FrankfurterReferenceRateProvider()

    rates = provider._parse_rates(
        [
            {
                "base": "EUR",
                "quote": "USD",
                "rate": 1.08,
                "date": "2026-12-11",
            },
            {
                "base": "EUR",
                "quote": "GBP",
                "rate": 0.86,
                "date": "2026-12-11",
            },
        ]
    )

    assert [rate.quote for rate in rates] == ["GBP", "USD"]


def test_parse_rates_rejects_non_positive_rate():
    provider = FrankfurterReferenceRateProvider()

    with pytest.raises(RuntimeError, match="non-positive"):
        provider._parse_rates(
            [
                {
                    "base": "EUR",
                    "quote": "USD",
                    "rate": 0,
                    "date": "2026-12-11",
                },
            ]
        )


def test_parse_rates_rejects_future_dated_reference_rate():
    provider = FrankfurterReferenceRateProvider()
    future_date = datetime.now(UTC).date() + timedelta(days=1)

    with pytest.raises(RuntimeError, match="future-dated"):
        provider._parse_rates(
            [
                {
                    "base": "USD",
                    "quote": "EUR",
                    "rate": "0.94",
                    "date": future_date.isoformat(),
                },
            ]
        )


def test_parse_rates_rejects_incomplete_record():
    provider = FrankfurterReferenceRateProvider()

    with pytest.raises(RuntimeError, match="incomplete"):
        provider._parse_rates(
            [{"base": "EUR", "quote": "USD"}]
        )


def test_currency_validation_normalizes_currency():
    provider = FrankfurterReferenceRateProvider()

    assert provider._validate_currency(" usd ") == "USD"


def test_currency_validation_rejects_invalid_currency():
    provider = FrankfurterReferenceRateProvider()

    with pytest.raises(ValueError):
        provider._validate_currency("US")


def test_quote_validation_rejects_base_currency():
    provider = FrankfurterReferenceRateProvider()

    with pytest.raises(ValueError, match="differ"):
        provider._validate_quotes(["USD", "EUR"], "EUR")


def test_quote_validation_removes_duplicates_and_sorts():
    provider = FrankfurterReferenceRateProvider()

    assert provider._validate_quotes(
        ["usd", "GBP", "USD"],
        "EUR",
    ) == ["GBP", "USD"]


def test_fetch_latest_rates_uses_http_response():
    async def run_test():
        def handler(request):
            assert request.url.path == "/v2/rates"
            assert request.url.params["base"] == "EUR"
            assert request.url.params["quotes"] == "UGX,USD"

            return httpx.Response(
                200,
                json=[
                    {
                        "base": "EUR",
                        "quote": "USD",
                        "rate": 1.08,
                        "date": "2026-12-11",
                    },
                ],
            )

        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(
            transport=transport,
        ) as client:
            provider = FrankfurterReferenceRateProvider(client)

            rates = await provider.fetch_latest_rates(
                base="eur",
                quotes=["USD", "UGX"],
            )

            assert len(rates) == 1
            assert rates[0].quote == "USD"

    asyncio.run(run_test())


def test_fetch_latest_rates_rejects_unexpected_response():
    async def run_test():
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"unexpected": "response"},
            )
        )

        async with httpx.AsyncClient(
            transport=transport,
        ) as client:
            provider = FrankfurterReferenceRateProvider(client)

            with pytest.raises(RuntimeError, match="unexpected"):
                await provider.fetch_latest_rates()

    asyncio.run(run_test())
