from decimal import Decimal

import pytest

from app.goals.strategy_priority import horizon_priority_for_goal_period
from app.risk.manager import AccountRiskState, CentralRiskManager, RiskPolicy
from app.strategies.contracts import StrategyHorizon
from app.strategies.coordinator import StrategyCoordinator

from tests.test_strategy_coordinator import StubEngine


@pytest.mark.parametrize(
    ("period", "expected"),
    [
        (
            "DAILY",
            (
                StrategyHorizon.SHORT_TERM,
                StrategyHorizon.INTRADAY,
                StrategyHorizon.LONG_TERM,
            ),
        ),
        (
            "WEEKLY",
            (
                StrategyHorizon.INTRADAY,
                StrategyHorizon.SHORT_TERM,
                StrategyHorizon.LONG_TERM,
            ),
        ),
        (
            "MONTHLY",
            (
                StrategyHorizon.INTRADAY,
                StrategyHorizon.LONG_TERM,
                StrategyHorizon.SHORT_TERM,
            ),
        ),
        (
            "YEARLY",
            (
                StrategyHorizon.LONG_TERM,
                StrategyHorizon.INTRADAY,
                StrategyHorizon.SHORT_TERM,
            ),
        ),
    ],
)
def test_goal_period_has_explicit_horizon_priority(period, expected):
    assert horizon_priority_for_goal_period(period) == expected


def test_unknown_goal_period_is_rejected():
    with pytest.raises(ValueError, match="Unsupported goal period"):
        horizon_priority_for_goal_period("UNSPECIFIED")


def test_goal_priority_changes_allocation_order_not_risk_limits():
    short_term = StubEngine()
    short_term.strategy_name = "short_term"
    short_term.horizon = StrategyHorizon.SHORT_TERM

    intraday = StubEngine()
    intraday.strategy_name = "intraday"
    intraday.horizon = StrategyHorizon.INTRADAY

    policy = RiskPolicy(
        account_currency="UGX",
        capital=Decimal("500000"),
        risk_per_trade=Decimal("1250"),
        daily_loss_limit=Decimal("5000"),
        weekly_loss_limit=Decimal("15000"),
        max_open_trades=2,
        minimum_reward_risk=Decimal("2"),
    )
    coordinator = StrategyCoordinator(
        [short_term, intraday],
        CentralRiskManager(policy),
        risk_per_unit_resolver=lambda signal: Decimal("25"),
    )

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(daily_loss=Decimal("3750")),
        horizon_priority=horizon_priority_for_goal_period("MONTHLY"),
    )

    assert [item.strategy_name for item in result] == ["intraday", "short_term"]
    assert result[0].risk_assessment.risk_budget == Decimal("1250")
    assert result[0].risk_assessment.eligible_for_human_review is True
    assert result[1].risk_assessment.eligible_for_human_review is False
    assert result[1].risk_assessment.risk_budget == Decimal("0")
