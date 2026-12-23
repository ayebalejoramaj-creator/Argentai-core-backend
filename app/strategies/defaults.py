"""Default strategy set used by Argentai's strategy coordinator."""

from app.strategies.engine import StrategyEngine
from app.strategies.initial_engines import (
    IntradayEmaTrendStrategy,
    LongTermSmaTrendStrategy,
    ShortTermEmaCrossoverStrategy,
)


def build_initial_strategy_engines() -> tuple[StrategyEngine, ...]:
    """Return a fresh instance of each configured initial strategy."""
    return (
        ShortTermEmaCrossoverStrategy(),
        IntradayEmaTrendStrategy(),
        LongTermSmaTrendStrategy(),
    )
