"""Connect processed market intelligence to human-reviewed strategy proposals."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.goals.strategy_priority import horizon_priority_for_goal_period
from app.intelligence.processor import (
    IntelligenceProcessingResult,
    IntelligenceProcessor,
)
from app.market_data.providers import MarketCandle, MarketQuote
from app.news.providers import EconomicEventData, NewsArticleData
from app.risk.manager import AccountRiskState, CentralRiskManager, RiskPolicy
from app.strategies.contracts import StrategyHorizon
from app.strategies.coordinator import (
    RiskPerUnitResolver,
    StrategyCoordinator,
    StrategyEvaluation,
)
from app.strategies.defaults import build_initial_strategy_engines


@dataclass(frozen=True)
class StrategyAnalysisResult:
    """Combined intelligence and strategy output for one analysis request."""

    intelligence: IntelligenceProcessingResult
    evaluations: tuple[StrategyEvaluation, ...]


class StrategyAnalysisService:
    """Analyse supplied market data and produce risk-gated proposals only."""

    def __init__(
        self,
        *,
        risk_policy: RiskPolicy,
        risk_per_unit_resolver: RiskPerUnitResolver | None = None,
        intelligence_processor: IntelligenceProcessor | None = None,
    ) -> None:
        self._processor = intelligence_processor or IntelligenceProcessor()
        self._coordinator = StrategyCoordinator(
            engines=build_initial_strategy_engines(),
            risk_manager=CentralRiskManager(risk_policy),
            risk_per_unit_resolver=risk_per_unit_resolver,
        )

    def analyse(
        self,
        *,
        instruments: Sequence[str],
        timeframe: str,
        articles: Sequence[NewsArticleData],
        events: Sequence[EconomicEventData],
        candles: Sequence[MarketCandle],
        quotes: Sequence[MarketQuote],
        account_state: AccountRiskState,
        goal_period: str | None = None,
        horizon_priority: Sequence[StrategyHorizon] | None = None,
    ) -> StrategyAnalysisResult:
        """Process evidence, then evaluate in optional goal-prioritised order."""
        if not instruments:
            raise ValueError("At least one instrument must be provided.")
        if goal_period is not None and horizon_priority is not None:
            raise ValueError("Provide goal_period or horizon_priority, not both.")
        if goal_period is not None:
            horizon_priority = horizon_priority_for_goal_period(goal_period)

        intelligence = self._processor.process(
            instruments=list(instruments),
            articles=list(articles),
            events=list(events),
            candles=list(candles),
            quotes=list(quotes),
        )
        evaluations = self._coordinator.evaluate(
            instruments=instruments,
            timeframe=timeframe,
            candles=candles,
            quotes=quotes,
            evidence=intelligence.context.evidence,
            account_state=account_state,
            horizon_priority=horizon_priority,
        )
        return StrategyAnalysisResult(
            intelligence=intelligence,
            evaluations=evaluations,
        )
