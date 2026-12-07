from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx

from app.market_data.providers import (
    MarketCandle,
    MarketDataProviderAdapter,
)


class AlphaVantageProvider(MarketDataProviderAdapter):
    """Alpha Vantage adapter for historical Forex candles."""

    BASE_URL = "https://www.alphavantage.co/query"
    REQUEST_TIMEOUT = 20.0

    TIMEFRAME_MAP = {
        "1d": "FX_DAILY",
        "1w": "FX_WEEKLY",
        "1mo": "FX_MONTHLY",
    }

    RESPONSE_KEYS = {
        "1d": "Time Series FX (Daily)",
        "1w": "Time Series FX (Weekly)",
        "1mo": "Time Series FX (Monthly)",
    }

    def __init__(
        self,
        api_key: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.client = client

        if not self.api_key:
            raise ValueError("Alpha Vantage API key cannot be empty.")

    @property
    def provider_name(self) -> str:
        return "alpha_vantage"

    async def fetch_candles(
        self,
        instrument: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[MarketCandle]:

        if timeframe not in self.TIMEFRAME_MAP:
            raise ValueError(
                f"Unsupported Alpha Vantage timeframe: {timeframe}. "
                "Free Forex candles support daily, weekly and monthly data."
            )

        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError(
                "Start and end timestamps must be timezone-aware."
            )

        start_utc = start.astimezone(UTC)
        end_utc = end.astimezone(UTC)

        if start_utc >= end_utc:
            raise ValueError("Start time must be earlier than end time.")

        from_symbol, to_symbol = self._parse_instrument(instrument)

        function = self.TIMEFRAME_MAP[timeframe]

        params = {
            "function": function,
            "from_symbol": from_symbol,
            "to_symbol": to_symbol,
            "outputsize": "full",
            "apikey": self.api_key,
        }

        payload = await self._request(params)

        response_key = self.RESPONSE_KEYS[timeframe]
        values = payload.get(response_key)

        if not isinstance(values, dict):
            raise RuntimeError(
                "Alpha Vantage returned an invalid Forex time-series response."
            )

        received_at = datetime.now(UTC)
        symbol = f"{from_symbol}/{to_symbol}"

        source_reference = (
            f"{self.BASE_URL}"
            f"?function={function}"
            f"&from_symbol={from_symbol}"
            f"&to_symbol={to_symbol}"
        )

        candles: list[MarketCandle] = []

        for date_value, item in values.items():
            if not isinstance(item, dict):
                continue

            timestamp = self._parse_timestamp(date_value)

            if not start_utc <= timestamp <= end_utc:
                continue

            try:
                candle = MarketCandle(
                    instrument=symbol,
                    timeframe=timeframe,
                    timestamp=timestamp,
                    open=Decimal(str(item["1. open"])),
                    high=Decimal(str(item["2. high"])),
                    low=Decimal(str(item["3. low"])),
                    close=Decimal(str(item["4. close"])),
                    volume=None,
                    source_reference=source_reference,
                    received_at=received_at,
                    provider_name=self.provider_name,
                )
            except (KeyError, ValueError, TypeError) as exc:
                raise RuntimeError(
                    "Alpha Vantage returned an incomplete Forex candle."
                ) from exc

            candles.append(candle)

        return sorted(
            candles,
            key=lambda candle: candle.timestamp,
        )

    async def fetch_quote(
        self,
        instrument: str,
    ) -> None:
        # This endpoint does not provide genuine bid/ask quotes.
        return None

    async def _request(
        self,
        params: dict[str, str],
    ) -> dict[str, Any]:

        if self.client is not None:
            response = await self.client.get(
                self.BASE_URL,
                params=params,
                timeout=self.REQUEST_TIMEOUT,
            )
        else:
            async with httpx.AsyncClient(
                timeout=self.REQUEST_TIMEOUT
            ) as client:
                response = await client.get(
                    self.BASE_URL,
                    params=params,
                )

        response.raise_for_status()

        payload = response.json()

        if not isinstance(payload, dict):
            raise RuntimeError(
                "Alpha Vantage returned an unexpected response."
            )

        error_message = (
            payload.get("Error Message")
            or payload.get("Note")
            or payload.get("Information")
        )

        if error_message:
            raise RuntimeError(
                f"Alpha Vantage response: {error_message}"
            )

        return payload

    @staticmethod
    def _parse_instrument(instrument: str) -> tuple[str, str]:

        normalized = instrument.strip().upper().replace("/", "")

        if len(normalized) != 6 or not normalized.isalpha():
            raise ValueError(
                "Forex instrument must use a six-letter currency pair, "
                "for example EURUSD or EUR/USD."
            )

        return normalized[:3], normalized[3:]

    @staticmethod
    def _parse_timestamp(value: str) -> datetime:

        try:
            timestamp = datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise RuntimeError(
                f"Invalid Alpha Vantage candle date: {value}"
            ) from exc

        return timestamp.replace(tzinfo=UTC)
