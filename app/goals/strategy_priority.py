"""Conservative mapping from an explicit income-goal period to analysis order."""

from app.strategies.contracts import StrategyHorizon

# This changes evaluation order only. It is not a claim that a horizon is
# profitable or more likely to meet the target.
_GOAL_HORIZON_ORDER = {
    "DAILY": (
        StrategyHorizon.SHORT_TERM,
        StrategyHorizon.INTRADAY,
        StrategyHorizon.LONG_TERM,
    ),
    "WEEKLY": (
        StrategyHorizon.INTRADAY,
        StrategyHorizon.SHORT_TERM,
        StrategyHorizon.LONG_TERM,
    ),
    "MONTHLY": (
        StrategyHorizon.INTRADAY,
        StrategyHorizon.LONG_TERM,
        StrategyHorizon.SHORT_TERM,
    ),
    "YEARLY": (
        StrategyHorizon.LONG_TERM,
        StrategyHorizon.INTRADAY,
        StrategyHorizon.SHORT_TERM,
    ),
}


def horizon_priority_for_goal_period(
    period: str,
) -> tuple[StrategyHorizon, ...]:
    """Return a documented display/allocation order for one explicit goal period."""
    try:
        return _GOAL_HORIZON_ORDER[period.upper()]
    except (AttributeError, KeyError) as exc:
        raise ValueError(f"Unsupported goal period: {period!r}") from exc
