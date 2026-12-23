from dataclasses import replace
from datetime import datetime

from app.market_data.providers import (
    MarketCandle,
    MarketQuote,
)
from app.market_data.registry import MarketDataProviderRegistry
from app.market_data.validation import (
    MarketDataValidationError,
    validate_candle,
    validate_quote,
)


class MarketDataIngestionService:
    """
    Collects market information from registered providers.

    Provider identity is attached by the registry-backed ingestion path.
    Structurally valid data is not automatically marked as verified evidence.
    """

    def __init__(
        self,
        registry: MarketDataProviderRegistry,
    ) -> None:
        self.registry = registry

    async def collect_candles(
        self,
        provider_name: str,
        instrument: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[MarketCandle]:
        self._validate_time_range(start, end)

        provider = self.registry.get(provider_name)
        actual_provider_name = provider.provider_name.strip().lower()

        candles = await provider.fetch_candles(
            instrument=instrument,
            timeframe=timeframe,
            start=start,
            end=end,
        )

        validated: list[MarketCandle] = []
        for candle in candles:
            if candle.instrument != instrument:
                raise MarketDataValidationError(
                    "Provider returned a candle for a different instrument."
                )
            if candle.timeframe != timeframe:
                raise MarketDataValidationError(
                    "Provider returned a candle for a different timeframe."
                )

            identified = replace(
                candle,
                provider_name=actual_provider_name,
            )
            validate_candle(identified)
            if not start <= identified.timestamp <= end:
                raise MarketDataValidationError(
                    "Provider returned a candle outside the requested time range."
                )
            validated.append(identified)

        return sorted(
            validated,
            key=lambda candle: candle.timestamp,
        )

    async def collect_quote(
        self,
        provider_name: str,
        instrument: str,
    ) -> MarketQuote | None:
        provider = self.registry.get(provider_name)
        actual_provider_name = provider.provider_name.strip().lower()

        quote = await provider.fetch_quote(instrument)
        if quote is None:
            return None

        if quote.instrument != instrument:
            raise MarketDataValidationError(
                "Provider returned a quote for a different instrument."
            )

        identified = replace(
            quote,
            provider_name=actual_provider_name,
        )
        return validate_quote(identified)

    @staticmethod
    def _validate_time_range(
        start: datetime,
        end: datetime,
    ) -> None:
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError(
                "Collection time range must include timezones."
            )

        if start >= end:
            raise ValueError(
                "Start time must be earlier than end time."
            )
