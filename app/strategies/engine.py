"""Common interface and input context for independent strategy engines."""

from dataclasses import dataclass
from typing import Protocol

from app.intelligence.context import IntelligenceEvidence
from app.market_data.providers import MarketCandle, MarketQuote
from app.strategies.contracts import StrategyHorizon, StrategySignal


@dataclass(frozen=True)
class StrategyMarketContext:
    """Read-only market and evidence snapshot supplied to one engine."""

    instrument: str
    timeframe: str
    candles: tuple[MarketCandle, ...]
    quotes: tuple[MarketQuote, ...]
    evidence: tuple[IntelligenceEvidence, ...]


class StrategyEngine(Protocol):
    """Independent strategy implementation; it can propose, never execute."""

    @property
    def strategy_name(self) -> str: ...

    @property
    def strategy_version(self) -> str: ...

    @property
    def horizon(self) -> StrategyHorizon: ...

    def generate(self, context: StrategyMarketContext) -> StrategySignal:
        """Return one signal for the supplied instrument and timeframe."""
        ...
