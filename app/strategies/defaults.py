"""Configured core trading methodologies and supplementary indicators."""

from app.strategies.core_engines import (
    BreakoutRetestStrategy,
    RangeTradingStrategy,
    TrendPullbackStrategy,
)
from app.strategies.engine import StrategyEngine
from app.strategies.initial_engines import (
    IntradayEmaTrendStrategy,
    LongTermSmaTrendStrategy,
    ShortTermEmaCrossoverStrategy,
)


def build_initial_strategy_engines() -> tuple[StrategyEngine, ...]:
    """Return the core methodologies plus supplementary EMA/SMA engines."""
    return (
        TrendPullbackStrategy(),
        BreakoutRetestStrategy(),
        RangeTradingStrategy(),
        ShortTermEmaCrossoverStrategy(),
        IntradayEmaTrendStrategy(),
        LongTermSmaTrendStrategy(),
    )
