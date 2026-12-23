from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.providers import MarketCandle
from app.risk.manager import AccountRiskState, RiskPolicy, RiskRejection
from app.strategies.contracts import SignalDecision
from app.strategies.service import StrategyAnalysisService


def make_market_candles(count: int = 60) -> list[MarketCandle]:
    now = datetime.now(UTC)
    return [
        MarketCandle(
            instrument="EURUSD",
            timeframe="1h",
            timestamp=now - timedelta(hours=count - index),
            open=Decimal("1.10") + Decimal(index) / Decimal("10000"),
            high=Decimal("1.105") + Decimal(index) / Decimal("10000"),
            low=Decimal("1.095") + Decimal(index) / Decimal("10000"),
            close=Decimal("1.10") + Decimal(index) / Decimal("10000"),
            source_reference=f"candle-{index}",
            received_at=now - timedelta(hours=count - index),
            provider_name="test-provider",
        )
        for index in range(count)
    ]


def make_risk_policy() -> RiskPolicy:
    return RiskPolicy(
        account_currency="USD",
        capital=Decimal("10000"),
        risk_per_trade=Decimal("25"),
        daily_loss_limit=Decimal("100"),
        weekly_loss_limit=Decimal("300"),
        max_open_trades=2,
        minimum_reward_risk=Decimal("2"),
    )


def test_strategy_analysis_connects_intelligence_to_all_six_engines():
    service = StrategyAnalysisService(
        risk_policy=make_risk_policy(),
        risk_per_unit_resolver=lambda signal: Decimal("1"),
    )

    result = service.analyse(
        instruments=("EURUSD",),
        timeframe="1h",
        articles=(),
        events=(),
        candles=make_market_candles(),
        quotes=(),
        account_state=AccountRiskState(),
    )

    assert len(result.evaluations) == 6
    assert len(result.intelligence.instruments) == 1
    assert {item.strategy_name for item in result.evaluations} == {
        "short_term_ema_9_21",
        "intraday_ema_20_50",
        "long_term_sma_50_200",
        "core_trend_pullback",
        "core_breakout_retest",
        "core_range_trading",
    }


def test_unverified_market_data_cannot_pass_risk_gate():
    service = StrategyAnalysisService(
        risk_policy=make_risk_policy(),
        risk_per_unit_resolver=lambda signal: Decimal("1"),
    )

    result = service.analyse(
        instruments=("EURUSD",),
        timeframe="1h",
        articles=(),
        events=(),
        candles=make_market_candles(),
        quotes=(),
        account_state=AccountRiskState(),
    )

    directional = [
        item for item in result.evaluations
        if item.signal is not None and item.signal.decision != SignalDecision.NO_TRADE
    ]

    assert directional
    assert all(
        not item.risk_assessment.eligible_for_human_review
        for item in directional
    )
    assert all(
        RiskRejection.UNVERIFIED_EVIDENCE
        in item.risk_assessment.rejection_reasons
        for item in directional
    )


def test_directional_strategy_is_blocked_when_risk_per_unit_is_missing():
    service = StrategyAnalysisService(risk_policy=make_risk_policy())

    result = service.analyse(
        instruments=("EURUSD",),
        timeframe="1h",
        articles=(),
        events=(),
        candles=make_market_candles(),
        quotes=(),
        account_state=AccountRiskState(),
    )

    directional = [
        item for item in result.evaluations
        if item.signal is not None and item.signal.decision != SignalDecision.NO_TRADE
    ]

    assert directional
    assert all(
        RiskRejection.INVALID_RISK_INPUT
        in item.risk_assessment.rejection_reasons
        for item in directional
    )
