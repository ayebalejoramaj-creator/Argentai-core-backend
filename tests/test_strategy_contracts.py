from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.intelligence.context import EvidenceStatus, EvidenceType
from app.strategies.contracts import (
    EvidenceReference,
    SignalDecision,
    StrategyHorizon,
    StrategySignal,
)


def make_evidence() -> EvidenceReference:
    return EvidenceReference(
        evidence_type=EvidenceType.MARKET_CANDLE,
        source="test_market_provider",
        source_reference="candle:EURUSD:H1:2026-12-23T10:00:00Z",
        observed_at=datetime.now(UTC),
        verification_status=EvidenceStatus.VERIFIED,
        is_fresh=True,
        quality_score=Decimal("0.95"),
    )


def make_signal(**overrides) -> StrategySignal:
    values = {
        "instrument": "EURUSD",
        "timeframe": "1h",
        "horizon": StrategyHorizon.INTRADAY,
        "strategy_name": "test_intraday",
        "strategy_version": "1.0.0",
        "decision": SignalDecision.BUY,
        "rationale": "Test signal supported by a market candle.",
        "confidence": Decimal("0.80"),
        "proposed_entry": Decimal("1.1000"),
        "proposed_stop_loss": Decimal("1.0950"),
        "proposed_take_profit": Decimal("1.1100"),
        "evidence": (make_evidence(),),
    }
    values.update(overrides)
    return StrategySignal(**values)


def test_valid_buy_signal_is_accepted():
    signal = make_signal()

    assert signal.decision == SignalDecision.BUY
    assert signal.proposed_stop_loss < signal.proposed_entry
    assert signal.proposed_entry < signal.proposed_take_profit
    assert len(signal.evidence) == 1


def test_valid_sell_signal_is_accepted():
    signal = make_signal(
        decision=SignalDecision.SELL,
        proposed_entry=Decimal("1.1000"),
        proposed_stop_loss=Decimal("1.1050"),
        proposed_take_profit=Decimal("1.0900"),
    )

    assert signal.decision == SignalDecision.SELL


def test_no_trade_signal_does_not_require_prices_or_evidence():
    signal = make_signal(
        decision=SignalDecision.NO_TRADE,
        proposed_entry=None,
        proposed_stop_loss=None,
        proposed_take_profit=None,
        evidence=(),
        rationale="Evidence is insufficient; stand aside.",
    )

    assert signal.decision == SignalDecision.NO_TRADE
    assert signal.proposed_entry is None


def test_directional_signal_requires_all_three_prices():
    with pytest.raises(ValidationError, match="require entry"):
        make_signal(proposed_take_profit=None)


def test_directional_signal_requires_evidence():
    with pytest.raises(ValidationError, match="at least one evidence"):
        make_signal(evidence=())


def test_buy_signal_rejects_incorrect_price_order():
    with pytest.raises(ValidationError, match="BUY prices"):
        make_signal(proposed_stop_loss=Decimal("1.1010"))


def test_sell_signal_rejects_incorrect_price_order():
    with pytest.raises(ValidationError, match="SELL prices"):
        make_signal(
            decision=SignalDecision.SELL,
            proposed_stop_loss=Decimal("1.0950"),
            proposed_take_profit=Decimal("1.1100"),
        )


def test_no_trade_rejects_trade_prices():
    with pytest.raises(ValidationError, match="cannot contain trade prices"):
        make_signal(
            decision=SignalDecision.NO_TRADE,
            rationale="No setup.",
        )


def test_confidence_must_be_between_zero_and_one():
    with pytest.raises(ValidationError):
        make_signal(confidence=Decimal("1.01"))


def test_evidence_timestamp_must_be_timezone_aware():
    with pytest.raises(ValidationError, match="timezone"):
        EvidenceReference(
            evidence_type=EvidenceType.MARKET_CANDLE,
            source="test_market_provider",
            observed_at=datetime(2026, 12, 23, 10, 0),
            verification_status=EvidenceStatus.VERIFIED,
            is_fresh=True,
            quality_score=Decimal("0.95"),
        )
