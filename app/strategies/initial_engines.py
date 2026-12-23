"""Initial, broker-neutral strategy rules for Argentai.

These engines create proposals only. They do not approve or execute trades.
All prices and risk calculations remain subject to the central risk gate.
"""

from abc import ABC, abstractmethod
from datetime import UTC, datetime
from decimal import Decimal

from app.intelligence.context import EvidenceType, IntelligenceEvidence
from app.intelligence.freshness import EvidenceFreshnessService
from app.intelligence.quality import EvidenceQualityService
from app.market_data.providers import MarketCandle
from app.strategies.contracts import (
    EvidenceReference,
    SignalDecision,
    StrategyHorizon,
    StrategySignal,
)
from app.strategies.engine import StrategyMarketContext


class _InitialStrategy(ABC):
    """Shared calculations and safe signal construction for initial strategies."""

    strategy_version = "1.0.0"
    atr_period = 14
    atr_stop_multiple = Decimal("1.5")
    reward_risk = Decimal("2")

    def generate(self, context: StrategyMarketContext) -> StrategySignal:
        candles = tuple(
            sorted(context.candles, key=lambda candle: candle.timestamp)
        )
        minimum = self.minimum_candles
        if len(candles) < minimum:
            return self._no_trade(
                context,
                f"Not enough candles: need at least {minimum}, received {len(candles)}.",
            )

        decision, reason = self._decide(candles)
        if decision == SignalDecision.NO_TRADE:
            return self._no_trade(context, reason)

        evidence = self._evidence_references(context.evidence)
        if not evidence:
            return self._no_trade(
                context,
                "No traceable market-candle evidence is available.",
            )

        entry = candles[-1].close
        atr = self._atr(candles, self.atr_period)
        if atr <= 0 or entry <= 0:
            return self._no_trade(context, "Market prices do not support a safe stop.")

        stop_distance = atr * self.atr_stop_multiple
        target_distance = stop_distance * self.reward_risk
        if decision == SignalDecision.BUY:
            stop = entry - stop_distance
            target = entry + target_distance
        else:
            stop = entry + stop_distance
            target = entry - target_distance

        if stop <= 0 or target <= 0:
            return self._no_trade(context, "Calculated stop or target is not positive.")

        return StrategySignal(
            instrument=context.instrument,
            timeframe=context.timeframe,
            horizon=self.horizon,
            strategy_name=self.strategy_name,
            strategy_version=self.strategy_version,
            decision=decision,
            rationale=(
                f"{reason} Entry is the latest candle close. "
                f"Stop is 1.5 ATR away; target is 2 times the stop distance. "
                "This is a proposal for human review, not an instruction to trade."
            ),
            confidence=Decimal("0.5"),
            generated_at=datetime.now(UTC),
            proposed_entry=entry,
            proposed_stop_loss=stop,
            proposed_take_profit=target,
            evidence=evidence,
        )

    @property
    @abstractmethod
    def strategy_name(self) -> str: ...

    @property
    @abstractmethod
    def horizon(self) -> StrategyHorizon: ...

    @property
    @abstractmethod
    def minimum_candles(self) -> int: ...

    @abstractmethod
    def _decide(
        self, candles: tuple[MarketCandle, ...]
    ) -> tuple[SignalDecision, str]: ...

    def _no_trade(
        self, context: StrategyMarketContext, reason: str
    ) -> StrategySignal:
        return StrategySignal(
            instrument=context.instrument,
            timeframe=context.timeframe,
            horizon=self.horizon,
            strategy_name=self.strategy_name,
            strategy_version=self.strategy_version,
            decision=SignalDecision.NO_TRADE,
            rationale=reason,
            confidence=Decimal("0"),
        )

    @staticmethod
    def _ema(
        values: list[Decimal], period: int
    ) -> list[Decimal | None]:
        if len(values) < period:
            return []
        multiplier = Decimal("2") / Decimal(period + 1)
        seeded = sum(values[:period]) / Decimal(period)
        result: list[Decimal | None] = [None] * (period - 1)
        result.append(seeded)
        previous = seeded
        for value in values[period:]:
            previous = (value - previous) * multiplier + previous
            result.append(previous)
        return result

    @staticmethod
    def _sma(values: list[Decimal], period: int) -> Decimal:
        return sum(values[-period:]) / Decimal(period)

    @staticmethod
    def _atr(candles: tuple[MarketCandle, ...], period: int) -> Decimal:
        ranges: list[Decimal] = []
        previous_close: Decimal | None = None
        for candle in candles:
            if previous_close is None:
                true_range = candle.high - candle.low
            else:
                true_range = max(
                    candle.high - candle.low,
                    abs(candle.high - previous_close),
                    abs(candle.low - previous_close),
                )
            ranges.append(true_range)
            previous_close = candle.close
        if len(ranges) < period:
            return Decimal("0")
        return sum(ranges[-period:]) / Decimal(period)

    @staticmethod
    def _evidence_references(
        evidence: tuple[IntelligenceEvidence, ...],
    ) -> tuple[EvidenceReference, ...]:
        freshness_service = EvidenceFreshnessService()
        quality_service = EvidenceQualityService()
        references: list[EvidenceReference] = []
        for item in evidence:
            if item.evidence_type != EvidenceType.MARKET_CANDLE:
                continue
            freshness = freshness_service.assess(item)
            quality = quality_service.assess(item)
            references.append(
                EvidenceReference(
                    evidence_type=item.evidence_type,
                    source=item.source,
                    source_reference=item.source_reference,
                    observed_at=item.observed_at,
                    verification_status=item.status,
                    is_fresh=freshness.is_fresh,
                    quality_score=Decimal(str(quality.quality_score)),
                )
            )
        return tuple(references)


class ShortTermEmaCrossoverStrategy(_InitialStrategy):
    """Short-term EMA 9/21 crossover strategy."""

    strategy_name = "short_term_ema_9_21"
    horizon = StrategyHorizon.SHORT_TERM
    minimum_candles = 22

    def _decide(
        self, candles: tuple[MarketCandle, ...]
    ) -> tuple[SignalDecision, str]:
        closes = [item.close for item in candles]
        fast = self._ema(closes, 9)
        slow = self._ema(closes, 21)
        if len(fast) < 2 or len(slow) < 2:
            return SignalDecision.NO_TRADE, "Insufficient EMA history."
        if fast[-2] <= slow[-2] and fast[-1] > slow[-1]:
            return SignalDecision.BUY, "EMA 9 crossed above EMA 21."
        if fast[-2] >= slow[-2] and fast[-1] < slow[-1]:
            return SignalDecision.SELL, "EMA 9 crossed below EMA 21."
        return SignalDecision.NO_TRADE, "No fresh EMA 9/21 crossover."


class IntradayEmaTrendStrategy(_InitialStrategy):
    """Intraday EMA 20/50 trend-confirmation strategy."""

    strategy_name = "intraday_ema_20_50"
    horizon = StrategyHorizon.INTRADAY
    minimum_candles = 51

    def _decide(
        self, candles: tuple[MarketCandle, ...]
    ) -> tuple[SignalDecision, str]:
        closes = [item.close for item in candles]
        fast = self._ema(closes, 20)
        slow = self._ema(closes, 50)
        if not fast or not slow:
            return SignalDecision.NO_TRADE, "Insufficient EMA history."
        if fast[-1] > slow[-1] and closes[-1] > fast[-1]:
            return SignalDecision.BUY, "EMA 20 is above EMA 50 and price is above EMA 20."
        if fast[-1] < slow[-1] and closes[-1] < fast[-1]:
            return SignalDecision.SELL, "EMA 20 is below EMA 50 and price is below EMA 20."
        return SignalDecision.NO_TRADE, "Intraday trend is not clearly confirmed."


class LongTermSmaTrendStrategy(_InitialStrategy):
    """Long-term SMA 50/200 trend-confirmation strategy."""

    strategy_name = "long_term_sma_50_200"
    horizon = StrategyHorizon.LONG_TERM
    minimum_candles = 200

    def _decide(
        self, candles: tuple[MarketCandle, ...]
    ) -> tuple[SignalDecision, str]:
        closes = [item.close for item in candles]
        sma_50 = self._sma(closes, 50)
        sma_200 = self._sma(closes, 200)
        if sma_50 > sma_200 and closes[-1] > sma_50:
            return SignalDecision.BUY, "SMA 50 is above SMA 200 and price is above SMA 50."
        if sma_50 < sma_200 and closes[-1] < sma_50:
            return SignalDecision.SELL, "SMA 50 is below SMA 200 and price is below SMA 50."
        return SignalDecision.NO_TRADE, "Long-term trend is not clearly confirmed."
