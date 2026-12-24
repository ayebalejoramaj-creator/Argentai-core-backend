"""Coordinates independent strategies and applies the central risk gate.

The coordinator does not approve or execute trades. Missing or untrusted
position-risk inputs block directional proposals from human-review eligibility.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.intelligence.context import IntelligenceEvidence
from app.market_data.providers import MarketCandle, MarketQuote
from app.risk.manager import AccountRiskState, CentralRiskManager, RiskAssessment
from app.risk.sizing import RiskPerUnitCalculationError
from app.strategies.contracts import StrategyHorizon, StrategySignal
from app.strategies.engine import StrategyEngine, StrategyMarketContext
from app.strategies.market_regime import MarketRegime, MarketRegimeDetector

RiskPerUnitResolver = Callable[[StrategySignal], Decimal | None]


@dataclass(frozen=True)
class StrategyEvaluation:
    """One engine's output and risk decision, or its visible failure."""

    strategy_name: str
    instrument: str
    timeframe: str
    signal: StrategySignal | None
    risk_assessment: RiskAssessment | None
    error: str | None = None
    market_regime: MarketRegime = MarketRegime.UNCERTAIN
    market_regime_reason: str = "Market regime was not assessed."


class StrategyCoordinator:
    """Run each engine independently, then pass valid proposals to risk."""

    def __init__(
        self,
        engines: Sequence[StrategyEngine],
        risk_manager: CentralRiskManager,
        risk_per_unit_resolver: RiskPerUnitResolver | None = None,
    ) -> None:
        names = [engine.strategy_name for engine in engines]
        if len(names) != len(set(names)):
            raise ValueError("Strategy engine names must be unique.")
        self._engines = tuple(engines)
        self._risk_manager = risk_manager
        self._risk_per_unit_resolver = risk_per_unit_resolver

    def evaluate(
        self,
        *,
        instruments: Sequence[str],
        timeframe: str,
        candles: Sequence[MarketCandle],
        quotes: Sequence[MarketQuote],
        evidence: Sequence[IntelligenceEvidence],
        account_state: AccountRiskState,
        horizon_priority: Sequence[StrategyHorizon] | None = None,
    ) -> tuple[StrategyEvaluation, ...]:
        """Evaluate engines in goal-aware order without changing risk policy."""
        if not instruments:
            raise ValueError("At least one instrument must be provided.")
        if not timeframe.strip():
            raise ValueError("Timeframe cannot be blank.")

        engines = self._engines
        if horizon_priority:
            rank = {horizon: index for index, horizon in enumerate(horizon_priority)}
            engines = tuple(
                sorted(
                    self._engines,
                    key=lambda engine: rank.get(engine.horizon, len(rank)),
                )
            )

        evaluations: list[StrategyEvaluation] = []
        current_account_state = account_state

        for instrument in instruments:
            instrument_candles = tuple(
                item
                for item in candles
                if item.instrument == instrument and item.timeframe == timeframe
            )
            instrument_quotes = tuple(
                item for item in quotes if item.instrument == instrument
            )
            instrument_evidence = tuple(
                item
                for item in evidence
                if not item.instruments or instrument in item.instruments
            )
            regime_assessment = MarketRegimeDetector().classify(instrument_candles)
            context = StrategyMarketContext(
                instrument=instrument,
                timeframe=timeframe,
                candles=instrument_candles,
                quotes=instrument_quotes,
                evidence=instrument_evidence,
            )

            for engine in engines:
                try:
                    signal = engine.generate(context)
                    self._validate_engine_signal(engine, signal, context)
                    risk_per_unit = None
                    if self._risk_per_unit_resolver is not None:
                        try:
                            risk_per_unit = self._risk_per_unit_resolver(signal)
                        except RiskPerUnitCalculationError:
                            risk_per_unit = None
                    assessment = self._risk_manager.assess(
                        signal,
                        current_account_state,
                        risk_per_unit,
                    )
                    if assessment.eligible_for_human_review:
                        current_account_state = current_account_state.model_copy(
                            update={
                                "pending_proposals": current_account_state.pending_proposals + 1,
                                "open_risk_reserved": (
                                    current_account_state.open_risk_reserved
                                    + assessment.risk_budget
                                ),
                            }
                        )
                    evaluations.append(
                        StrategyEvaluation(
                            strategy_name=engine.strategy_name,
                            instrument=instrument,
                            timeframe=timeframe,
                            signal=signal,
                            risk_assessment=assessment,
                            market_regime=regime_assessment.regime,
                            market_regime_reason=regime_assessment.reason,
                        )
                    )
                except Exception as exc:
                    evaluations.append(
                        StrategyEvaluation(
                            strategy_name=engine.strategy_name,
                            instrument=instrument,
                            timeframe=timeframe,
                            signal=None,
                            risk_assessment=None,
                            error=f"{type(exc).__name__}: {exc}",
                            market_regime=regime_assessment.regime,
                            market_regime_reason=regime_assessment.reason,
                        )
                    )

        return tuple(evaluations)

    @staticmethod
    def _validate_engine_signal(
        engine: StrategyEngine,
        signal: StrategySignal,
        context: StrategyMarketContext,
    ) -> None:
        """Prevent an engine from returning a signal under another identity."""
        expected = (
            engine.strategy_name,
            engine.strategy_version,
            engine.horizon,
            context.instrument,
            context.timeframe,
        )
        actual = (
            signal.strategy_name,
            signal.strategy_version,
            signal.horizon,
            signal.instrument,
            signal.timeframe,
        )
        if actual != expected:
            raise ValueError(
                "Strategy signal identity does not match its engine and input."
            )
