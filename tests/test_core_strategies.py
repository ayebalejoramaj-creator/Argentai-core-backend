from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.intelligence.context import EvidenceStatus, EvidenceType, IntelligenceEvidence
from app.market_data.providers import MarketCandle
from app.strategies.contracts import SignalDecision
from app.strategies.core_engines import (
    BreakoutRetestStrategy,
    RangeTradingStrategy,
    TrendPullbackStrategy,
)
from app.strategies.engine import StrategyMarketContext
from app.strategies.market_regime import MarketRegime, MarketRegimeDetector


def candle(index: int, open_: str, high: str, low: str, close: str) -> MarketCandle:
    return MarketCandle(
        instrument="EURUSD",
        timeframe="1h",
        timestamp=datetime.now(UTC) - timedelta(hours=100 - index),
        open=Decimal(open_),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        source_reference=f"candle-{index}",
        provider_name="test-provider",
    )


def evidence() -> IntelligenceEvidence:
    now = datetime.now(UTC)
    return IntelligenceEvidence(
        evidence_type=EvidenceType.MARKET_CANDLE,
        source="test-provider",
        source_reference="verified-test-candles",
        observed_at=now,
        published_at=now,
        received_at=now,
        status=EvidenceStatus.VERIFIED,
        content="Verified synthetic candle fixture.",
        instruments=("EURUSD",),
    )


def context(candles: list[MarketCandle]) -> StrategyMarketContext:
    return StrategyMarketContext(
        instrument="EURUSD",
        timeframe="1h",
        candles=tuple(candles),
        quotes=(),
        evidence=(evidence(),),
    )


def test_regime_detector_identifies_trending_up():
    candles = [
        candle(i, str(100 + i * 0.2), str(100.05 + i * 0.2),
               str(99.95 + i * 0.2), str(100 + i * 0.2))
        for i in range(50)
    ]

    result = MarketRegimeDetector().classify(candles)

    assert result.regime == MarketRegime.TRENDING_UP


def test_regime_detector_identifies_compressed_range():
    candles = [
        candle(i, "100", "100.05", "99.95", "100.00" if i % 2 else "100.02")
        for i in range(50)
    ]

    result = MarketRegimeDetector().classify(candles)

    assert result.regime == MarketRegime.RANGING


def test_regime_detector_returns_uncertain_with_insufficient_history():
    result = MarketRegimeDetector().classify([])

    assert result.regime == MarketRegime.UNCERTAIN


def test_breakout_retest_requires_retest_after_breakout():
    candles = [
        candle(i, "100", "100.10", "99.90", "100")
        for i in range(22)
    ]
    candles.append(candle(22, "100", "100.60", "100.00", "100.50"))
    candles.append(candle(23, "100.30", "100.45", "100.05", "100.40"))

    result = BreakoutRetestStrategy().generate(context(candles))

    assert result.decision == SignalDecision.BUY
    assert "retested and held" in result.rationale
    assert result.proposed_take_profit / result.proposed_entry > Decimal("1")


def test_breakout_without_retest_is_not_a_trade():
    candles = [
        candle(i, "100", "100.10", "99.90", "100")
        for i in range(22)
    ]
    candles.append(candle(22, "100", "100.60", "100.00", "100.50"))
    candles.append(candle(23, "100.55", "101.00", "100.50", "100.90"))

    result = BreakoutRetestStrategy().generate(context(candles))

    assert result.decision == SignalDecision.NO_TRADE


def test_trend_pullback_requires_trend_and_rejection_confirmation():
    closes = [Decimal("100") + Decimal(i) / Decimal("5") for i in range(59)]
    ema20 = TrendPullbackStrategy._ema(closes, 20)[-1]
    close = ema20 + Decimal("0.01")
    open_ = ema20 - Decimal("0.01")
    candles = [
        candle(i, str(value), str(value + Decimal("0.05")),
               str(value - Decimal("0.05")), str(value))
        for i, value in enumerate(closes)
    ]
    candles.append(
        candle(59, str(open_), str(close + Decimal("0.03")),
               str(ema20 - Decimal("0.02")), str(close))
    )

    result = TrendPullbackStrategy().generate(context(candles))

    assert result.decision == SignalDecision.BUY
    assert "pullback held" in result.rationale


def test_range_strategy_requires_boundary_reversal_and_room_for_two_r():
    candles = [
        candle(i, "99.56", "99.585", "99.535", "99.56")
        for i in range(50)
    ]
    candles[35] = candle(35, "99.56", "99.90", "99.50", "99.56")
    candles[-1] = candle(49, "99.55", "99.60", "99.54", "99.58")

    result = RangeTradingStrategy().generate(context(candles))

    assert result.decision == SignalDecision.BUY
    assert result.proposed_take_profit is not None
    assert result.proposed_stop_loss is not None
    assert result.proposed_entry is not None
    assert (
        result.proposed_take_profit - result.proposed_entry
    ) / (
        result.proposed_entry - result.proposed_stop_loss
    ) == Decimal("2")


def test_range_strategy_does_not_trade_a_trending_market():
    candles = [
        candle(i, str(100 + i * 0.2), str(100.05 + i * 0.2),
               str(99.95 + i * 0.2), str(100 + i * 0.2))
        for i in range(50)
    ]

    result = RangeTradingStrategy().generate(context(candles))

    assert result.decision == SignalDecision.NO_TRADE
