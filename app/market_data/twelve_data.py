
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx

from app.market_data.providers import (
    MarketCandle,
    MarketDataProviderAdapter,
)


class TwelveDataProvider(MarketDataProviderAdapter):
    """Twelve Data REST adapter for historical and intraday candles."""

    BASE_URL = "https://api.twelvedata.com"
    REQUEST_TIMEOUT = 20.0

    TIMEFRAME_MAP = {
        "1m": "1min",
        "5m": "5min",
        "15m": "15min",
        "30m": "30min",
        "1h": "1h",
        "4h": "4h",
        "1d": "1day",
        "1w": "1week",
        "1mo": "1month",
    }

    def __init__(
        self,
        api_key: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.client = client

        if not self.api_key:
            raise ValueError("Twelve Data API key cannot be empty.")

    @property
    def provider_name(self) -> str:
        return "twelve_data"

    async def fetch_candles(
        self,
        instrument: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[MarketCandle]:

        symbol = instrument.strip()

        if not symbol:
            raise ValueError("Instrument cannot be empty.")

        if timeframe not in self.TIMEFRAME_MAP:
            raise ValueError(
                f"Unsupported Twelve Data timeframe: {timeframe}"
            )

        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("Start and end timestamps must be timezone-aware.")

        start_utc = start.astimezone(UTC)
        end_utc = end.astimezone(UTC)

        if start_utc >= end_utc:
            raise ValueError("Start time must be earlier than end time.")

        interval = self.TIMEFRAME_MAP[timeframe]

        params = {
            "symbol": symbol,
            "interval": interval,
            "start_date": start_utc.isoformat(timespec="seconds"),
            "end_date": end_utc.isoformat(timespec="seconds"),
            "timezone": "UTC",
            "order": "ASC",
        }

        payload = await self._request_time_series(params)

        values = payload.get("values")

        if not isinstance(values, list):
            raise RuntimeError(
                "Twelve Data returned an invalid time-series response."
            )

        received_at = datetime.now(UTC)

        source_reference = (
            f"{self.BASE_URL}/time_series"
            f"?symbol={symbol}&interval={interval}"
        )

        candles: list[MarketCandle] = []

        for item in values:
            if not isinstance(item, dict):
                continue

            timestamp = self._parse_timestamp(item.get("datetime"))

            if not start_utc <= timestamp <= end_utc:
                continue

            try:
                candle = MarketCandle(
                    instrument=symbol,
                    timeframe=timeframe,
                    timestamp=timestamp,
                    open=Decimal(str(item["open"])),
                    high=Decimal(str(item["high"])),
                    low=Decimal(str(item["low"])),
                    close=Decimal(str(item["close"])),
                    volume=(
                        Decimal(str(item["volume"]))
                        if item.get("volume") is not None
                        else None
                    ),
                    source_reference=source_reference,
                    received_at=received_at,
                    provider_name=self.provider_name,
                )
            except (KeyError, ValueError, TypeError) as exc:
                raise RuntimeError(
                    "Twelve Data returned an incomplete candle."
                ) from exc

            candles.append(candle)

        return sorted(candles, key=lambda candle: candle.timestamp)

    async def fetch_quote(
        self,
        instrument: str,
    ) -> None:
        # This REST adapter does not manufacture bid/ask prices.
        # Genuine bid/ask streaming is handled separately where available.
        return None

    async def _request_time_series(
        self,
        params: dict[str, Any],
    ) -> dict[str, Any]:

        headers = {
            "Authorization": f"apikey {self.api_key}",
        }

        if self.client is not None:
            response = await self.client.get(
                f"{self.BASE_URL}/time_series",
                params=params,
                headers=headers,
            )
        else:
            async with httpx.AsyncClient(
                timeout=self.REQUEST_TIMEOUT
            ) as client:
                response = await client.get(
                    f"{self.BASE_URL}/time_series",
                    params=params,
                    headers=headers,
                )

        response.raise_for_status()

        payload = response.json()

        if not isinstance(payload, dict):
            raise RuntimeError(
                "Twelve Data returned an unexpected response."
            )

        if payload.get("status") == "error":
            message = payload.get("message", "Unknown provider error.")
            code = payload.get("code", "unknown")

            raise RuntimeError(
                f"Twelve Data error {code}: {message}"
            )

        return payload

    @staticmethod
    def _parse_timestamp(value: Any) -> datetime:

        if not isinstance(value, str):
            raise RuntimeError(
                "Twelve Data returned an invalid candle timestamp."
            )

        try:
            timestamp = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise RuntimeError(
                f"Invalid Twelve Data timestamp: {value}"
            ) from exc

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)

        return timestamp.astimezone(UTC)
