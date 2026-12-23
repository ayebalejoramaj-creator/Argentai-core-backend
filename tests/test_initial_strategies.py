from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.intelligence.context import (
    EvidenceStatus,
    EvidenceType,
    IntelligenceEvidence,
)
from app.market_data.providers import MarketCandle
from app.strategies.contracts import SignalDecision, StrategyHorizon
from app.strategies.engine import StrategyMarketContext
from app.strategies.initial_engines import (
    IntradayEmaTrendStrategy,
    LongTermSmaTrendStrategy,
    ShortTermEmaCrossoverStrategy,
)


def make_candles(count: int, rising: bool = True) -> tuple[MarketCandle, ...]:
    now = datetime.now(UTC)
    candles = []
    for index in range(count):
        close = Decimal("100") + (
            Decimal(index) / Decimal("10") if rising else Decimal("0")
        )
        candles.append(
            MarketCandle(
                instrument="EURUSD",
                timeframe="1h",
                timestamp=now - timedelta(hours=count - index),
                open=close,
                high=close + Decimal("0.5"),
                low=close - Decimal("0.5"),
                close=close,
                source_reference=f"candle-{index}",
                provider_name="test-provider",
            )
        )
    return tuple(candles)


def make_context(count: int, rising: bool = True) -> StrategyMarketContext:
    now = datetime.now(UTC)
    evidence = IntelligenceEvidence(
        evidence_type=EvidenceType.MARKET_CANDLE,
        source="test-provider",
        source_reference="test-candle-batch",
        observed_at=now,
        published_at=now,
        status=EvidenceStatus.VERIFIED,
        content="Verified test market candle batch.",
        instruments=("EURUSD",),
        received_at=now,
    )
    return StrategyMarketContext(
        instrument="EURUSD",
        timeframe="1h",
        candles=make_candles(count, rising),
        quotes=(),
        evidence=(evidence,),
    )


def make_crossover_context(final_close: Decimal) -> StrategyMarketContext:
    now = datetime.now(UTC)
    candles = []
    for index in range(22):
        close = final_close if index == 21 else Decimal("100")
        candles.append(
            MarketCandle(
                instrument="EURUSD",
                timeframe="1h",
                timestamp=now - timedelta(hours=22 - index),
                open=close,
                high=close + Decimal("0.5"),
                low=close - Decimal("0.5"),
                close=close,
                source_reference=f"crossover-candle-{index}",
                provider_name="test-provider",
            )
        )

    evidence = IntelligenceEvidence(
        evidence_type=EvidenceType.MARKET_CANDLE,
        source="test-provider",
        source_reference="verified-crossover-candles",
        observed_at=now,
        published_at=now,
        status=EvidenceStatus.VERIFIED,
        content="Verified test market candle batch.",
        instruments=("EURUSD",),
        received_at=now,
    )
    return StrategyMarketContext(
        instrument="EURUSD",
        timeframe="1h",
        candles=tuple(candles),
        quotes=(),
        evidence=(evidence,),
    )


def test_short_term_strategy_returns_no_trade_without_enough_candles():
    result = ShortTermEmaCrossoverStrategy().generate(make_context(10))

    assert result.decision == SignalDecision.NO_TRADE
    assert "at least 22" in result.rationale


def test_short_term_strategy_does_not_force_a_trade_without_a_crossover():
    result = ShortTermEmaCrossoverStrategy().generate(make_context(30))

    assert result.decision == SignalDecision.NO_TRADE


def test_short_term_strategy_detects_a_fresh_bullish_crossover():
    result = ShortTermEmaCrossoverStrategy().generate(
        make_crossover_context(Decimal("110"))
    )

    assert result.decision == SignalDecision.BUY
    assert "crossed above" in result.rationale
    assert result.proposed_stop_loss < result.proposed_entry
    assert result.proposed_take_profit > result.proposed_entry


def test_short_term_strategy_detects_a_fresh_bearish_crossover():
    result = ShortTermEmaCrossoverStrategy().generate(
        make_crossover_context(Decimal("90"))
    )

    assert result.decision == SignalDecision.SELL
    assert "crossed below" in result.rationale
    assert result.proposed_stop_loss > result.proposed_entry
    assert result.proposed_take_profit < result.proposed_entry


def test_intraday_strategy_confirms_a_rising_trend():
    result = IntradayEmaTrendStrategy().generate(make_context(60))

    assert result.horizon == StrategyHorizon.INTRADAY
    assert result.decision == SignalDecision.BUY
    assert result.proposed_stop_loss < result.proposed_entry
    assert result.proposed_take_profit > result.proposed_entry


def test_long_term_strategy_confirms_a_rising_trend():
    result = LongTermSmaTrendStrategy().generate(make_context(220))

    assert result.horizon == StrategyHorizon.LONG_TERM
    assert result.decision == SignalDecision.BUY
    assert result.proposed_stop_loss < result.proposed_entry
    assert result.proposed_take_profit > result.proposed_entry


def test_strategy_does_not_propose_direction_without_evidence():
    context = make_context(60)
    context = StrategyMarketContext(
        instrument=context.instrument,
        timeframe=context.timeframe,
        candles=context.candles,
        quotes=context.quotes,
        evidence=(),
    )

    result = IntradayEmaTrendStrategy().generate(context)

    assert result.decision == SignalDecision.NO_TRADE
    assert "evidence" in result.rationale.lower()


def test_initial_engines_use_distinct_names_and_horizons():
    engines = (
        ShortTermEmaCrossoverStrategy(),
        IntradayEmaTrendStrategy(),
        LongTermSmaTrendStrategy(),
    )

    assert len({engine.strategy_name for engine in engines}) == 3
    assert {engine.horizon for engine in engines} == {
        StrategyHorizon.SHORT_TERM,
        StrategyHorizon.INTRADAY,
        StrategyHorizon.LONG_TERM,
    }
    assert {engine.strategy_name for engine in engines} >= {
        "core_trend_pullback",
        "core_breakout_retest",
        "core_range_trading",
    }


def test_default_strategy_set_registers_all_three_horizons():
    from app.strategies.defaults import build_initial_strategy_engines

    engines = build_initial_strategy_engines()

    assert len(engines) == 6
    assert {engine.horizon for engine in engines} == {
        StrategyHorizon.SHORT_TERM,
        StrategyHorizon.INTRADAY,
        StrategyHorizon.LONG_TERM,
    }
