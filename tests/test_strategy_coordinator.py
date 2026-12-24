from datetime import UTC, datetime
from decimal import Decimal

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
from app.strategies.coordinator import StrategyCoordinator
from app.strategies.engine import StrategyMarketContext


class StubEngine:
    strategy_name = "stub_intraday"
    strategy_version = "1.0.0"
    horizon = StrategyHorizon.INTRADAY

    def __init__(self, decision=SignalDecision.BUY, fail=False):
        self.decision = decision
        self.fail = fail

    def generate(self, context: StrategyMarketContext) -> StrategySignal:
        if self.fail:
            raise RuntimeError("engine unavailable")
        evidence = EvidenceReference(
            evidence_type=EvidenceType.MARKET_CANDLE,
            source="test_provider",
            observed_at=datetime.now(UTC),
            verification_status=EvidenceStatus.VERIFIED,
            is_fresh=True,
            quality_score=Decimal("0.95"),
        )
        directional = self.decision != SignalDecision.NO_TRADE
        return StrategySignal(
            instrument=context.instrument,
            timeframe=context.timeframe,
            horizon=self.horizon,
            strategy_name=self.strategy_name,
            strategy_version=self.strategy_version,
            decision=self.decision,
            rationale="Coordinator test proposal.",
            confidence=Decimal("0.8"),
            proposed_entry=Decimal("1.1000") if directional else None,
            proposed_stop_loss=Decimal("1.0950") if directional else None,
            proposed_take_profit=Decimal("1.1100") if directional else None,
            evidence=(evidence,) if directional else (),
        )


def make_risk_manager():
    policy = RiskPolicy(
        account_currency="UGX",
        capital=Decimal("500000"),
        risk_per_trade=Decimal("1250"),
        daily_loss_limit=Decimal("5000"),
        weekly_loss_limit=Decimal("15000"),
        max_open_trades=2,
        minimum_reward_risk=Decimal("2"),
    )
    return CentralRiskManager(policy)


def test_directional_proposal_is_blocked_without_position_risk_resolver():
    coordinator = StrategyCoordinator([StubEngine()], make_risk_manager())

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(),
    )

    assert len(result) == 1
    assert result[0].signal is not None
    assert result[0].risk_assessment is not None
    assert result[0].risk_assessment.eligible_for_human_review is False
    assert RiskRejection.INVALID_RISK_INPUT in (
        result[0].risk_assessment.rejection_reasons
    )


def test_valid_proposal_passes_risk_gate_but_is_not_approved():
    coordinator = StrategyCoordinator(
        [StubEngine()],
        make_risk_manager(),
        risk_per_unit_resolver=lambda signal: Decimal("25"),
    )

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(),
    )

    assert result[0].risk_assessment is not None
    assert result[0].risk_assessment.eligible_for_human_review is True
    assert not hasattr(result[0], "approved")


def test_no_trade_is_preserved_as_a_non_action():
    coordinator = StrategyCoordinator(
        [StubEngine(decision=SignalDecision.NO_TRADE)],
        make_risk_manager(),
    )

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(),
    )

    assert result[0].signal is not None
    assert result[0].signal.decision == SignalDecision.NO_TRADE
    assert RiskRejection.NO_TRADE in (
        result[0].risk_assessment.rejection_reasons
    )


def test_engine_failure_is_reported_and_does_not_stop_other_engines():
    working = StubEngine()
    failing = StubEngine(fail=True)
    failing.strategy_name = "stub_failing"

    coordinator = StrategyCoordinator(
        [working, failing],
        make_risk_manager(),
        risk_per_unit_resolver=lambda signal: Decimal("25"),
    )

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(),
    )

    assert len(result) == 2
    assert result[0].risk_assessment is not None
    assert result[1].error == "RuntimeError: engine unavailable"


def test_duplicate_engine_names_are_rejected():
    try:
        StrategyCoordinator([StubEngine(), StubEngine()], make_risk_manager())
    except ValueError as exc:
        assert "unique" in str(exc)
    else:
        raise AssertionError("Duplicate engine names should be rejected.")


def test_engine_cannot_return_a_signal_for_another_instrument():
    engine = StubEngine()
    original_generate = engine.generate

    def wrong_instrument(context):
        signal = original_generate(context)
        return signal.model_copy(update={"instrument": "GBPUSD"})

    engine.generate = wrong_instrument
    coordinator = StrategyCoordinator(
        [engine],
        make_risk_manager(),
        risk_per_unit_resolver=lambda signal: Decimal("25"),
    )

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(),
    )

    assert result[0].signal is None
    assert "identity does not match" in result[0].error


def test_unavailable_verified_sizing_is_a_risk_input_failure_not_engine_error():
    from app.risk.sizing import RiskPerUnitCalculationError

    def unavailable_resolver(signal):
        raise RiskPerUnitCalculationError("No verified contract specification.")

    coordinator = StrategyCoordinator(
        [StubEngine()],
        make_risk_manager(),
        risk_per_unit_resolver=unavailable_resolver,
    )

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(),
    )

    assert result[0].error is None
    assert result[0].signal is not None
    assert result[0].risk_assessment is not None
    assert result[0].risk_assessment.eligible_for_human_review is False
    assert RiskRejection.INVALID_RISK_INPUT in (
        result[0].risk_assessment.rejection_reasons
    )



def test_coordinator_reserves_each_eligible_proposal_before_assessing_next():
    first = StubEngine()
    first.strategy_name = "first_strategy"
    second = StubEngine()
    second.strategy_name = "second_strategy"
    third = StubEngine()
    third.strategy_name = "third_strategy"
    coordinator = StrategyCoordinator(
        [first, second, third],
        make_risk_manager(),
        risk_per_unit_resolver=lambda signal: Decimal("25"),
    )

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(daily_loss=Decimal("3000")),
    )

    assert result[0].risk_assessment.eligible_for_human_review is True
    assert result[0].risk_assessment.risk_budget == Decimal("1250")
    assert result[1].risk_assessment.eligible_for_human_review is True
    assert result[1].risk_assessment.risk_budget == Decimal("750")
    assert result[2].risk_assessment.eligible_for_human_review is False
    assert RiskRejection.RISK_BUDGET_EXCEEDED in result[2].risk_assessment.rejection_reasons



def test_pending_proposals_count_toward_maximum_open_positions():
    coordinator = StrategyCoordinator(
        [StubEngine()],
        make_risk_manager(),
        risk_per_unit_resolver=lambda signal: Decimal("25"),
    )

    result = coordinator.evaluate(
        instruments=["EURUSD"],
        timeframe="1h",
        candles=[],
        quotes=[],
        evidence=[],
        account_state=AccountRiskState(
            open_trades=1,
            pending_proposals=1,
        ),
    )

    assert result[0].risk_assessment.eligible_for_human_review is False
    assert RiskRejection.MAX_OPEN_TRADES in result[0].risk_assessment.rejection_reasons
