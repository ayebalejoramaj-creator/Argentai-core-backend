from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.intelligence.context import EvidenceStatus, EvidenceType
from app.risk.manager import (
    AccountRiskState,
    CentralRiskManager,
    RiskPolicy,
    RiskRejection,
)
from app.strategies.contracts import (
    EvidenceReference,
    SignalDecision,
    StrategyHorizon,
    StrategySignal,
)


@pytest.fixture
def policy() -> RiskPolicy:
    return RiskPolicy(
        account_currency="UGX",
        capital=Decimal("500000"),
        risk_per_trade=Decimal("1250"),
        daily_loss_limit=Decimal("5000"),
        weekly_loss_limit=Decimal("15000"),
        max_open_trades=2,
        minimum_reward_risk=Decimal("2.0"),
    )


def make_signal(
    *,
    decision: SignalDecision = SignalDecision.BUY,
    verified: bool = True,
    fresh: bool = True,
    entry: str = "1.1000",
    stop: str = "1.0950",
    target: str = "1.1100",
) -> StrategySignal:
    evidence = EvidenceReference(
        evidence_type=EvidenceType.MARKET_CANDLE,
        source="test_provider",
        observed_at=datetime.now(UTC),
        verification_status=(
            EvidenceStatus.VERIFIED if verified else EvidenceStatus.UNVERIFIED
        ),
        is_fresh=fresh,
        quality_score=Decimal("0.95"),
    )
    return StrategySignal(
        instrument="EURUSD",
        timeframe="1h",
        horizon=StrategyHorizon.INTRADAY,
        strategy_name="test_strategy",
        strategy_version="1.0.0",
        decision=decision,
        rationale="A test proposal backed by market evidence.",
        confidence=Decimal("0.8"),
        proposed_entry=Decimal(entry) if decision != SignalDecision.NO_TRADE else None,
        proposed_stop_loss=Decimal(stop) if decision != SignalDecision.NO_TRADE else None,
        proposed_take_profit=Decimal(target) if decision != SignalDecision.NO_TRADE else None,
        evidence=(evidence,) if decision != SignalDecision.NO_TRADE else (),
    )


def test_valid_signal_is_eligible_for_human_review(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is True
    assert result.risk_budget == Decimal("1250")
    assert result.position_size_units == Decimal("50.00000000")
    assert result.reward_risk_ratio == Decimal("2")


def test_no_trade_is_never_eligible(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(decision=SignalDecision.NO_TRADE),
        AccountRiskState(),
        risk_per_unit=None,
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.NO_TRADE in result.rejection_reasons


def test_daily_loss_limit_blocks_proposal(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(daily_loss=Decimal("5000")),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.DAILY_LOSS_LIMIT in result.rejection_reasons


def test_weekly_loss_limit_blocks_proposal(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(weekly_loss=Decimal("15000")),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.WEEKLY_LOSS_LIMIT in result.rejection_reasons


def test_maximum_open_trades_blocks_proposal(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(open_trades=2),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.MAX_OPEN_TRADES in result.rejection_reasons


def test_unverified_evidence_blocks_proposal(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(verified=False),
        AccountRiskState(),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.UNVERIFIED_EVIDENCE in result.rejection_reasons


def test_stale_evidence_blocks_proposal(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(fresh=False),
        AccountRiskState(),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.STALE_EVIDENCE in result.rejection_reasons


def test_reward_risk_below_policy_is_hard_rejection(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(target="1.1050"),
        AccountRiskState(),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.INSUFFICIENT_REWARD_RISK in result.rejection_reasons
    assert result.reward_risk_ratio == Decimal("1")


def test_missing_risk_per_unit_fails_closed(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(),
        risk_per_unit=None,
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.INVALID_RISK_INPUT in result.rejection_reasons


def test_remaining_daily_loss_budget_caps_position_size(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(daily_loss=Decimal("4000")),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is True
    assert result.risk_budget == Decimal("1000")
    assert result.position_size_units == Decimal("40.00000000")


def test_policy_rejects_risk_above_account_capital():
    with pytest.raises(ValueError):
        RiskPolicy(
            account_currency="UGX",
            capital=Decimal("1000"),
            risk_per_trade=Decimal("1250"),
            daily_loss_limit=Decimal("500"),
            weekly_loss_limit=Decimal("900"),
            max_open_trades=2,
            minimum_reward_risk=Decimal("2"),
        )


def test_loss_beyond_limit_returns_zero_budget_and_blocks(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(daily_loss=Decimal("6000")),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert result.risk_budget == Decimal("0")
    assert result.position_size_units == Decimal("0E-8")
    assert RiskRejection.DAILY_LOSS_LIMIT in result.rejection_reasons


def test_open_position_risk_reservation_reduces_new_position_budget(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(open_trades=1, open_risk_reserved=Decimal("500")),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is True
    assert result.risk_budget == Decimal("1250")


def test_open_risk_reservation_caps_position_size_to_remaining_daily_budget(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(open_risk_reserved=Decimal("4000")),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is True
    assert result.risk_budget == Decimal("1000")
    assert result.position_size_units == Decimal("40.00000000")


def test_open_risk_reservation_exhausting_daily_budget_blocks_new_position(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(open_risk_reserved=Decimal("5000")),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert result.risk_budget == Decimal("0")
    assert RiskRejection.RISK_BUDGET_EXCEEDED in result.rejection_reasons
