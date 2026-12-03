
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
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


@dataclass(frozen=True)
class MarketQuote:
    instrument: str
    timestamp: datetime
    bid: Decimal
    ask: Decimal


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
