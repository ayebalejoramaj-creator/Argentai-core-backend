from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.goals.strategy_priority import horizon_priority_for_goal_period
from app.intelligence.context import EvidenceStatus, EvidenceType
from app.risk.manager import AccountRiskState, CentralRiskManager, RiskPolicy
from app.strategies.contracts import (
    EvidenceReference,
    SignalDecision,
    StrategyHorizon,
    StrategySignal,
)
from app.strategies.coordinator import StrategyCoordinator
from app.strategies.engine import StrategyMarketContext


class PriorityTestEngine:
    strategy_version = "1.0.0"

    def __init__(self, name, horizon):
        self.strategy_name = name
        self.horizon = horizon

    def generate(self, context: StrategyMarketContext) -> StrategySignal:
        evidence = EvidenceReference(
            evidence_type=EvidenceType.MARKET_CANDLE,
            source="test_provider",
            observed_at=datetime.now(UTC),
            verification_status=EvidenceStatus.VERIFIED,
            is_fresh=True,
            quality_score=Decimal("0.95"),
        )
        return StrategySignal(
            instrument=context.instrument,
            timeframe=context.timeframe,
            horizon=self.horizon,
            strategy_name=self.strategy_name,
            strategy_version=self.strategy_version,
            decision=SignalDecision.BUY,
            rationale="Priority ordering test only.",
            confidence=Decimal("0.8"),
            proposed_entry=Decimal("1.1000"),
            proposed_stop_loss=Decimal("1.0950"),
            proposed_take_profit=Decimal("1.1100"),
            evidence=(evidence,),
        )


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
    short_term = PriorityTestEngine("short_term", StrategyHorizon.SHORT_TERM)
    intraday = PriorityTestEngine("intraday", StrategyHorizon.INTRADAY)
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
