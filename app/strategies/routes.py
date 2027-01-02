"""Owner-protected, read-only strategy analysis endpoint."""

import asyncio
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette import status

from app.approvals.service import create_review_request
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.core.config import settings
from app.db.session import get_db
from app.goals.models import IncomeGoal
from app.goals.strategy_priority import horizon_priority_for_goal_period
from app.intelligence.context import EvidenceStatus, EvidenceType
from app.intelligence.processor import IntelligenceProcessor
from app.knowledge.service import KnowledgeService
from app.market_data.storage import MarketDataStorageService
from app.news.storage import NewsStorageService
from app.risk.account_models import AccountSettings
from app.risk.ledger import build_account_risk_state
from app.risk.manager import AccountRiskState, RiskPolicy
from app.risk.portfolio_advisories import build_portfolio_correlation_advisory
from app.strategies.service import StrategyAnalysisService

router = APIRouter(prefix="/api/v1/strategies", tags=["Strategies"])


class StrategyAnalysisRequest(BaseModel):
    """Explicit analysis inputs; risk state is loaded from the journal ledger."""

    provider_name: str = Field(default="twelve_data", min_length=1, max_length=100)
    instrument: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="1h", min_length=1, max_length=10)
    lookback_hours: int = Field(default=500, ge=1, le=8760)
    environment: str = Field(default="DEMO", pattern="^(DEMO|LIVE|BACKTEST)$")
    news_provider_name: str = Field(default="official_rss", min_length=1, max_length=100)
    calendar_provider_name: str = Field(default="showmytrades", min_length=1, max_length=100)
    risk_policy: RiskPolicy | None = None
    account_state: AccountRiskState | None = None


def _evaluation_payload(item) -> dict:
    return {
        "strategy_name": item.strategy_name,
        "instrument": item.instrument,
        "timeframe": item.timeframe,
        "market_regime": item.market_regime.value,
        "market_regime_reason": item.market_regime_reason,
        "signal": (
            item.signal.model_dump(mode="json") if item.signal is not None else None
        ),
        "risk_assessment": (
            item.risk_assessment.model_dump(mode="json")
            if item.risk_assessment is not None
            else None
        ),
        "error": item.error,
    }


def _unavailable_correlation_advisory(reason: str) -> dict:
    return {
        "status": "UNAVAILABLE",
        "reason": reason,
        "minimum_aligned_returns": 30,
        "comparisons": [],
        "history_quality": [],
        "advisory_only": True,
    }


@router.post("/analyse")
async def analyse_strategies(
    request: StrategyAnalysisRequest,
    http_request: Request,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Assess proposals and reserve eligible risk for human review."""
    ingestion = getattr(http_request.app.state, "market_data_ingestion", None)
    if ingestion is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Market-data ingestion service is unavailable.",
        )

    provider_name = request.provider_name.strip().lower()
    if provider_name not in ingestion.registry.list_providers():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested market-data provider is not registered.",
        )

    # Risk limits are loaded from server configuration. The request field remains
    # optional for backwards compatibility but is never trusted or applied.
    account_settings = session.get(AccountSettings, owner.id)
    account_capital = (
        account_settings.capital
        if account_settings is not None
        else settings.risk_account_capital
    )
    baseline_capital = settings.risk_account_capital
    if baseline_capital <= 0:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The configured reference risk policy is invalid.",
        )
    # Preserve the approved 0.25% / 1% / 3% risk ratios when the owner
    # changes declared capital. Open-trade and minimum-R:R limits stay fixed.
    risk_policy = RiskPolicy(
        account_currency=(
            account_settings.currency if account_settings is not None
            else settings.risk_account_currency
        ).upper(),
        capital=account_capital,
        risk_per_trade=account_capital * settings.risk_per_trade / baseline_capital,
        daily_loss_limit=(
            account_capital * settings.risk_daily_loss_limit / baseline_capital
        ),
        weekly_loss_limit=(
            account_capital * settings.risk_weekly_loss_limit / baseline_capital
        ),
        max_open_trades=settings.risk_max_open_trades,
        minimum_reward_risk=settings.risk_minimum_reward_risk,
    )

    instrument = request.instrument.strip().upper()
    timeframe = request.timeframe.strip().lower()
    end = datetime.now(UTC)
    start = end - timedelta(hours=request.lookback_hours)

    news_ingestion = getattr(http_request.app.state, "news_ingestion", None)
    if news_ingestion is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="News and economic-event ingestion is unavailable.",
        )

    news_provider_name = request.news_provider_name.strip().lower()
    calendar_provider_name = request.calendar_provider_name.strip().lower()
    available_news_providers = news_ingestion.registry.list_providers()
    if news_provider_name not in available_news_providers:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested news provider is not registered.",
        )
    if calendar_provider_name not in available_news_providers:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested economic-calendar provider is not registered.",
        )

    news_start = end - timedelta(hours=min(request.lookback_hours, 168))
    event_start = end - timedelta(hours=min(request.lookback_hours, 5.5))
    event_end = end + timedelta(days=7)

    try:
        candles, quote, articles, events = await asyncio.gather(
            ingestion.collect_candles(
                provider_name=provider_name,
                instrument=instrument,
                timeframe=timeframe,
                start=start,
                end=end,
            ),
            ingestion.collect_quote(
                provider_name=provider_name,
                instrument=instrument,
            ),
            news_ingestion.collect_news(
                provider_name=news_provider_name,
                start=news_start,
                end=end,
            ),
            news_ingestion.collect_economic_events(
                provider_name=calendar_provider_name,
                start=event_start,
                end=event_end,
            ),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Market, news, quote, or economic-event collection failed; "
                "no strategy analysis was run."
            ),
        ) from exc

    quotes = [quote] if quote is not None else []

    # Persist the exact validated observations used for this analysis so
    # chat, charts, and later analysis can retrieve source-backed evidence.
    try:
        market_storage = MarketDataStorageService(session)
        stored_candles = market_storage.save_candles(
            provider_name=provider_name,
            candles=candles,
        )
        stored_quotes = (
            market_storage.save_quote(provider_name, quote)
            if quote is not None
            else 0
        )
        news_storage = NewsStorageService(session)
        stored_articles = news_storage.save_articles(articles)
        stored_events = news_storage.save_economic_events(events)
        session.commit()
    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Provider data was fetched but could not be persisted; "
                "strategy analysis was stopped."
            ),
        ) from exc

    try:
        if session.get_bind().dialect.name == "postgresql":
            lock_key = (
                f"argentai-risk:{request.environment}:"
                f"{risk_policy.account_currency.upper()}"
            )
            session.execute(
                select(func.pg_advisory_xact_lock(func.hashtext(lock_key)))
            )

        account_state, ledger_issues = build_account_risk_state(
            session,
            environment=request.environment,
            policy=risk_policy,
            now=end,
        )
        matching_goals = session.scalars(
            select(IncomeGoal).where(
                IncomeGoal.is_active.is_(True),
                IncomeGoal.currency == risk_policy.account_currency.upper(),
                IncomeGoal.environment == request.environment,
                IncomeGoal.effective_from <= end,
                (IncomeGoal.effective_until.is_(None))
                | (IncomeGoal.effective_until > end),
            )
        ).all()
    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "The journal risk ledger or goal context could not be read; "
                "analysis was stopped."
            ),
        ) from exc

    # Correlation is a read-only advisory. A savepoint keeps an unavailable
    # history query from disturbing the authoritative risk-ledger transaction.
    open_instruments = [
        name
        for name, count in account_state.instrument_open_positions.items()
        if count > 0
    ]
    try:
        with session.begin_nested():
            portfolio_correlation_advisory = build_portfolio_correlation_advisory(
                session,
                candidate_instrument=instrument,
                open_instruments=open_instruments,
                provider_name=provider_name,
                timeframe=timeframe,
                start=start,
                end=end,
            )
    except Exception:
        portfolio_correlation_advisory = _unavailable_correlation_advisory(
            "PERSISTED_HISTORY_LOOKUP_FAILED"
        )

    # Only a single unambiguous active goal is allowed to influence ordering.
    active_goal = matching_goals[0] if len(matching_goals) == 1 else None
    goal_period = active_goal.period if active_goal is not None else None
    goal_context = (
        {
            "id": str(active_goal.id),
            "period": active_goal.period,
            "target_amount": str(active_goal.target_amount),
            "currency": active_goal.currency,
            "environment": active_goal.environment,
            "target_rate": (
                str(active_goal.target_rate)
                if active_goal.target_rate is not None
                else None
            ),
            "goal_priority_applied": True,
        }
        if active_goal is not None
        else {
            "goal_priority_applied": False,
            "reason": (
                "NO_ACTIVE_GOAL"
                if not matching_goals
                else "MULTIPLE_ACTIVE_GOALS_AMBIGUOUS"
            ),
        }
    )

    risk_per_unit_resolver = getattr(
        http_request.app.state,
        "risk_per_unit_resolver",
        None,
    )
    if risk_per_unit_resolver is not None and not callable(risk_per_unit_resolver):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configured risk-sizing resolver is invalid.",
        )
    instrument_specifications = getattr(
        http_request.app.state, "instrument_specifications", ()
    )
    conversion_rates = list(
        getattr(http_request.app.state, "currency_conversion_rates", ())
    )
    live_exchange_rate_provider = getattr(
        http_request.app.state, "live_exchange_rate_provider", None
    )
    live_conversion_rate_status = "NOT_REQUIRED_OR_NOT_CONFIGURED"
    matching_specification = next(
        (
            item
            for item in instrument_specifications
            if item.instrument == instrument
        ),
        None,
    )
    has_broker_rate = (
        matching_specification is not None
        and any(
            (
                (
                    item.source_currency == matching_specification.quote_currency
                    and item.target_currency == risk_policy.account_currency
                )
                or (
                    item.source_currency == risk_policy.account_currency
                    and item.target_currency == matching_specification.quote_currency
                )
            )
            and item.verified
            and item.risk_usable
            and timedelta(0) <= end - item.observed_at <= timedelta(minutes=15)
            for item in conversion_rates
        )
    )
    if (
        risk_per_unit_resolver is None
        and matching_specification is not None
        and matching_specification.verified
        and matching_specification.quote_currency != risk_policy.account_currency
    ):
        if has_broker_rate:
            live_conversion_rate_status = "BROKER_CONVERSION_RATE_AVAILABLE"
        elif live_exchange_rate_provider is not None:
            try:
                market_reference_rate = await live_exchange_rate_provider.fetch_rate(
                    matching_specification.quote_currency,
                    risk_policy.account_currency,
                )
                conversion_rates.append(market_reference_rate)
                live_conversion_rate_status = (
                    "MARKET_REFERENCE_ONLY_NOT_USED_FOR_RISK"
                )
            except Exception as exc:
                live_conversion_rate_status = (
                    f"UNAVAILABLE_{type(exc).__name__.upper()}"
                )
        else:
            live_conversion_rate_status = "PROVIDER_NOT_CONFIGURED"

    conversion_rates = tuple(conversion_rates)
    service = StrategyAnalysisService(
        risk_policy=risk_policy,
        risk_per_unit_resolver=risk_per_unit_resolver,
        instrument_specifications=(
            () if risk_per_unit_resolver is not None else instrument_specifications
        ),
        conversion_rates=(
            () if risk_per_unit_resolver is not None else conversion_rates
        ),
        intelligence_processor=IntelligenceProcessor(
            knowledge_service=KnowledgeService(session),
        ),
    )
    try:
        result = service.analyse(
            instruments=(instrument,),
            timeframe=timeframe,
            articles=articles,
            events=events,
            candles=candles,
            quotes=quotes,
            account_state=account_state,
            goal_period=goal_period,
        )
    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Intelligence evidence could not be assembled; analysis was stopped.",
        ) from exc

    approval_ids: dict[int, str] = {}
    try:
        for index, item in enumerate(result.evaluations):
            if (
                item.signal is not None
                and item.risk_assessment is not None
                and item.risk_assessment.eligible_for_human_review
            ):
                approval = create_review_request(
                    session,
                    signal=item.signal,
                    risk_assessment=item.risk_assessment,
                    requested_by=owner.id,
                    environment=request.environment,
                    risk_currency=risk_policy.account_currency,
                    portfolio_correlation_advisory=portfolio_correlation_advisory,
                )
                approval_ids[index] = str(approval.id)
        session.commit()
    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Eligible proposals could not be reserved; no review requests were saved.",
        ) from exc

    evaluations = []
    for index, item in enumerate(result.evaluations):
        payload = _evaluation_payload(item)
        payload["approval_id"] = approval_ids.get(index)
        payload["portfolio_correlation_advisory"] = portfolio_correlation_advisory
        evaluations.append(payload)
    return {
        "status": "success",
        "instrument": instrument,
        "timeframe": timeframe,
        "provider": provider_name,
        "environment": request.environment,
        "candles_received": len(candles),
        "quotes_received": len(quotes),
        "candles_stored": stored_candles,
        "quotes_stored": stored_quotes,
        "news_stored": stored_articles,
        "economic_events_stored": stored_events,
        "news_provider": news_provider_name,
        "news_received": len(articles),
        "calendar_provider": calendar_provider_name,
        "economic_events_received": len(events),
        "knowledge_references_received": sum(
            item.evidence_type == EvidenceType.KNOWLEDGE_REFERENCE
            for item in result.intelligence.context.evidence
        ),
        "evidence_status_counts": {
            evidence_status.value: sum(
                item.status == evidence_status
                for item in result.intelligence.context.evidence
            )
            for evidence_status in EvidenceStatus
        },
        "evaluations": evaluations,
        "portfolio_correlation_advisory": portfolio_correlation_advisory,
        "goal_context": goal_context,
        "strategy_horizon_priority": (
            [item.value for item in horizon_priority_for_goal_period(goal_period)]
            if goal_period is not None
            else []
        ),
        "account_state_source": "PERSISTENT_JOURNAL_LEDGER",
        "account_state": account_state.model_dump(mode="json"),
        "ledger_complete": account_state.ledger_complete,
        "ledger_issues": list(ledger_issues),
        "request_account_state_ignored": request.account_state is not None,
        "pending_proposals_reserved": len(approval_ids),
        "risk_policy_source": (
            "OWNER_ACCOUNT_SETTINGS"
            if account_settings is not None
            else "SERVER_CONFIGURATION_DEFAULT"
        ),
        "account_capital": str(account_capital),
        "account_currency": risk_policy.account_currency,
        "risk_policy": risk_policy.model_dump(mode="json"),
        "request_risk_policy_ignored": request.risk_policy is not None,
        "risk_per_unit_source": (
            "APP_CONFIGURED_RESOLVER_NOT_INDEPENDENTLY_VERIFIED"
            if risk_per_unit_resolver is not None
            else (
                "MISSING_VERIFIED_INSTRUMENT_SPECIFICATION"
                if matching_specification is None
                else (
                    "UNVERIFIED_INSTRUMENT_SPECIFICATION"
                    if not matching_specification.verified
                    else (
                        "VERIFIED_INSTRUMENT_SPECIFICATION_SAME_ACCOUNT_CURRENCY"
                        if matching_specification.quote_currency
                        == risk_policy.account_currency
                        else (
                            "VERIFIED_INSTRUMENT_AND_BROKER_CONVERSION_RATE"
                            if has_broker_rate
                            else (
                                "MARKET_REFERENCE_ONLY_NOT_RISK_USABLE"
                                if conversion_rates
                                else "MISSING_VERIFIED_BROKER_CONVERSION_RATE"
                            )
                        )
                    )
                )
            )
        ),
        "live_conversion_rate_status": live_conversion_rate_status,
        "risk_sizing_inputs": {
            "instrument_specifications_received": len(instrument_specifications),
            "conversion_rates_received": len(conversion_rates),
            "risk_usable_conversion_rates_received": sum(
                item.verified and item.risk_usable
                for item in conversion_rates
            ),
            "maximum_conversion_rate_age_seconds": 900,
            "instrument_specifications": [
                {
                    "instrument": item.instrument,
                    "quote_currency": item.quote_currency,
                    "contract_size": str(item.contract_size),
                    "price_increment": str(item.price_increment),
                    "position_unit": item.position_unit,
                    "verified": item.verified,
                    "source_name": item.source_name,
                    "source_reference": item.source_reference,
                    "verified_at": (
                        item.verified_at.isoformat()
                        if item.verified_at is not None
                        else None
                    ),
                }
                for item in instrument_specifications
            ],
            "currency_conversion_rates": [
                {
                    "source_currency": item.source_currency,
                    "target_currency": item.target_currency,
                    "rate": str(item.rate),
                    "observed_at": item.observed_at.isoformat(),
                    "verified": item.verified,
                    "risk_usable": item.risk_usable,
                    "source_name": item.source_name,
                    "source_reference": item.source_reference,
                }
                for item in conversion_rates
            ],
        },
        "human_approval_required": True,
        "trade_created": False,
        "order_submitted": False,
        "execution_enabled": False,
    }
