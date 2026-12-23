"""Core price-action strategies agreed for Argentai Phase 6 Stage 4.

These are distinct trading methodologies. The EMA/SMA engines remain
supplementary confirmation tools and are registered separately.
"""

from decimal import Decimal

from app.market_data.providers import MarketCandle
from app.strategies.contracts import SignalDecision, StrategyHorizon
from app.strategies.initial_engines import _InitialStrategy
from app.strategies.market_regime import MarketRegime, MarketRegimeDetector


class TrendPullbackStrategy(_InitialStrategy):
    """Trade a confirmed retracement and resumption inside an established trend."""

    strategy_name = "core_trend_pullback"
    horizon = StrategyHorizon.SHORT_TERM
    minimum_candles = 50

    def _decide(
        self, candles: tuple[MarketCandle, ...]
    ) -> tuple[SignalDecision, str]:
        assessment = MarketRegimeDetector().classify(candles)
        closes = [item.close for item in candles]
        ema20 = self._ema(closes, 20)[-1]
        ema50 = self._ema(closes, 50)[-1]
        latest = candles[-1]
        atr = self._atr(candles, self.atr_period)
        tolerance = atr * Decimal("0.20")

        if assessment.regime == MarketRegime.TRENDING_UP:
            if (
                latest.low <= ema20 + tolerance
                and latest.close > ema20
                and latest.close > latest.open
                and ema20 > ema50
            ):
                return SignalDecision.BUY, (
                    "Uptrend pullback held near EMA 20 and a bullish candle "
                    "closed back above the average."
                )
        if assessment.regime == MarketRegime.TRENDING_DOWN:
            if (
                latest.high >= ema20 - tolerance
                and latest.close < ema20
                and latest.close < latest.open
                and ema20 < ema50
            ):
                return SignalDecision.SELL, (
                    "Downtrend pullback failed near EMA 20 and a bearish candle "
                    "closed back below the average."
                )
        return SignalDecision.NO_TRADE, (
            f"Trend-pullback setup not confirmed. Regime: {assessment.regime.value}. "
            f"{assessment.reason}"
        )


class BreakoutRetestStrategy(_InitialStrategy):
    """Trade a confirmed retest after a close beyond a recent structure level."""

    strategy_name = "core_breakout_retest"
    horizon = StrategyHorizon.INTRADAY
    minimum_candles = 24
    structure_period = 20

    def _decide(
        self, candles: tuple[MarketCandle, ...]
    ) -> tuple[SignalDecision, str]:
        structure = candles[-(self.structure_period + 2) : -2]
        breakout, retest = candles[-2], candles[-1]
        if len(structure) < self.structure_period:
            return SignalDecision.NO_TRADE, "Insufficient breakout structure history."

        resistance = max(item.high for item in structure)
        support = min(item.low for item in structure)
        atr = self._atr(candles, self.atr_period)
        tolerance = atr * Decimal("0.20")

        if (
            breakout.close > resistance
            and retest.low <= resistance + tolerance
            and retest.close > resistance
            and retest.close > retest.open
        ):
            return SignalDecision.BUY, (
                "Price closed above the prior 20-candle resistance and the "
                "latest bullish candle retested and held that level."
            )
        if (
            breakout.close < support
            and retest.high >= support - tolerance
            and retest.close < support
            and retest.close < retest.open
        ):
            return SignalDecision.SELL, (
                "Price closed below the prior 20-candle support and the "
                "latest bearish candle retested and held below that level."
            )
        return SignalDecision.NO_TRADE, (
            "No confirmed breakout-and-retest pattern; a breakout alone is insufficient."
        )


class RangeTradingStrategy(_InitialStrategy):
    """Trade a confirmed reversal near a range boundary in a compressed regime."""

    strategy_name = "core_range_trading"
    horizon = StrategyHorizon.INTRADAY
    minimum_candles = 50
    range_period = 20

    def _decide(
        self, candles: tuple[MarketCandle, ...]
    ) -> tuple[SignalDecision, str]:
        assessment = MarketRegimeDetector().classify(candles)
        if assessment.regime != MarketRegime.RANGING:
            return SignalDecision.NO_TRADE, (
                "Range trading is disabled outside a classified ranging market. "
                f"Regime: {assessment.regime.value}."
            )

        recent = candles[-self.range_period :]
        ceiling = max(item.high for item in recent)
        floor = min(item.low for item in recent)
        width = ceiling - floor
        if width <= 0:
            return SignalDecision.NO_TRADE, "Range boundaries are invalid."

        latest = candles[-1]
        atr = self._atr(candles, self.atr_period)
        stop_distance = atr * self.atr_stop_multiple
        minimum_reward_space = stop_distance * self.reward_risk
        lower_zone = floor + width * Decimal("0.20")
        upper_zone = ceiling - width * Decimal("0.20")

        if (
            latest.close <= lower_zone
            and latest.close > latest.open
            and latest.close - floor >= stop_distance
            and (ceiling - latest.close) >= minimum_reward_space
        ):
            return SignalDecision.BUY, (
                "Price is near range support and a bullish reversal candle "
                "formed with room for at least the required 2R target."
            )
        if (
            latest.close >= upper_zone
            and latest.close < latest.open
            and ceiling - latest.close >= stop_distance
            and (latest.close - floor) >= minimum_reward_space
        ):
            return SignalDecision.SELL, (
                "Price is near range resistance and a bearish reversal candle "
                "formed with room for at least the required 2R target."
            )
        return SignalDecision.NO_TRADE, (
            "No sufficiently supported reversal at a range boundary."
        )
