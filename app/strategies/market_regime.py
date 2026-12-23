"""Deterministic market-regime classification for strategy selection.

This is a transparent technical classification, not a prediction. It uses
completed candle data only and returns UNCERTAIN when history is inadequate.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.market_data.providers import MarketCandle


class MarketRegime(StrEnum):
    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    RANGING = "RANGING"
    VOLATILE = "VOLATILE"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True)
class MarketRegimeAssessment:
    regime: MarketRegime
    reason: str
    atr: Decimal | None = None
    trend_spread_atr: Decimal | None = None
    recent_range_atr: Decimal | None = None


class MarketRegimeDetector:
    """Classify the latest 50 candles using EMA alignment and ATR-normalized range."""

    minimum_candles = 50
    atr_period = 14
    trend_threshold_atr = Decimal("0.35")
    range_threshold_atr = Decimal("0.20")
    maximum_range_atr = Decimal("8")

    def classify(
        self,
        candles: tuple[MarketCandle, ...] | list[MarketCandle],
    ) -> MarketRegimeAssessment:
        ordered = tuple(sorted(candles, key=lambda item: item.timestamp))
        if len(ordered) < self.minimum_candles:
            return MarketRegimeAssessment(
                MarketRegime.UNCERTAIN,
                f"Need {self.minimum_candles} candles to classify market regime.",
            )

        recent = ordered[-self.minimum_candles :]
        closes = [item.close for item in recent]
        atr = self._atr(recent[-self.atr_period :])
        if atr <= 0:
            return MarketRegimeAssessment(
                MarketRegime.UNCERTAIN,
                "ATR is not positive; market regime cannot be classified.",
            )

        ema_fast = self._ema(closes, 20)
        ema_slow = self._ema(closes, 50)
        spread = abs(ema_fast - ema_slow) / atr
        recent_range = (
            max(item.high for item in recent[-20:])
            - min(item.low for item in recent[-20:])
        ) / atr

        if spread >= self.trend_threshold_atr:
            if ema_fast > ema_slow and closes[-1] > ema_fast:
                regime = MarketRegime.TRENDING_UP
                reason = "EMA 20 is materially above EMA 50 and price is above EMA 20."
            elif ema_fast < ema_slow and closes[-1] < ema_fast:
                regime = MarketRegime.TRENDING_DOWN
                reason = "EMA 20 is materially below EMA 50 and price is below EMA 20."
            else:
                regime = MarketRegime.UNCERTAIN
                reason = "Moving averages diverge, but price confirmation is absent."
        elif spread <= self.range_threshold_atr and recent_range <= self.maximum_range_atr:
            regime = MarketRegime.RANGING
            reason = "EMA spread is compressed and recent range is contained."
        elif recent_range > self.maximum_range_atr:
            regime = MarketRegime.VOLATILE
            reason = "Recent trading range is unusually wide relative to ATR."
        else:
            regime = MarketRegime.UNCERTAIN
            reason = "Market structure does not meet a clear regime threshold."

        return MarketRegimeAssessment(
            regime=regime,
            reason=reason,
            atr=atr,
            trend_spread_atr=spread,
            recent_range_atr=recent_range,
        )

    @staticmethod
    def _ema(values: list[Decimal], period: int) -> Decimal:
        multiplier = Decimal("2") / Decimal(period + 1)
        current = sum(values[:period]) / Decimal(period)
        for value in values[period:]:
            current = (value - current) * multiplier + current
        return current

    @staticmethod
    def _atr(candles: tuple[MarketCandle, ...]) -> Decimal:
        ranges: list[Decimal] = []
        previous_close: Decimal | None = None
        for candle in candles:
            true_range = candle.high - candle.low
            if previous_close is not None:
                true_range = max(
                    true_range,
                    abs(candle.high - previous_close),
                    abs(candle.low - previous_close),
                )
            ranges.append(true_range)
            previous_close = candle.close
        return sum(ranges) / Decimal(len(ranges))
