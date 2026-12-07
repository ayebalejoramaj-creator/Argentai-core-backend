
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal


@dataclass(frozen=True)
class MarketCandle:
    instrument: str
    timeframe: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None
    source_reference: str | None = None
    received_at: datetime = field(
        default_factory=lambda: datetime.now(UTC)
    )
    provider_name: str | None = None


@dataclass(frozen=True)
class MarketQuote:
    instrument: str
    timestamp: datetime
    bid: Decimal
    ask: Decimal
    source_reference: str | None = None
    received_at: datetime = field(
        default_factory=lambda: datetime.now(UTC)
    )
    provider_name: str | None = None


class MarketDataProviderAdapter(ABC):
    """
    Common interface for all Argentai market-data providers.

    Individual providers must implement these methods.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass

    @abstractmethod
    async def fetch_candles(
        self,
        instrument: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[MarketCandle]:
        pass

    @abstractmethod
    async def fetch_quote(
        self,
        instrument: str,
    ) -> MarketQuote:
        pass
