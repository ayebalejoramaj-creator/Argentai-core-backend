"""Owner-protected, read-only strategy analysis endpoint."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette import status

from app.approvals.service import create_review_request
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.session import get_db
from app.goals.models import IncomeGoal
from app.goals.strategy_priority import horizon_priority_for_goal_period
from app.risk.ledger import build_account_risk_state
from app.risk.manager import AccountRiskState, RiskPolicy
from app.strategies.service import StrategyAnalysisService

router = APIRouter(prefix="/api/v1/strategies", tags=["Strategies"])


class StrategyAnalysisRequest(BaseModel):
    """Explicit analysis inputs; risk state is loaded from the journal ledger."""

    provider_name: str = Field(default="twelve_data", min_length=1, max_length=100)
    instrument: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="1h", min_length=1, max_length=10)
    lookback_hours: int = Field(default=500, ge=1, le=8760)
    environment: str = Field(default="DEMO", pattern="^(DEMO|LIVE|BACKTEST)$")
    risk_policy: RiskPolicy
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

    instrument = request.instrument.strip().upper()
    timeframe = request.timeframe.strip().lower()
    end = datetime.now(UTC)
    start = end - timedelta(hours=request.lookback_hours)

    try:
        candles = await ingestion.collect_candles(
            provider_name=provider_name,
            instrument=instrument,
            timeframe=timeframe,
            start=start,
            end=end,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Market-data collection failed; no strategy analysis was run.",
        ) from exc

    try:
        if session.get_bind().dialect.name == "postgresql":
            lock_key = (
                f"argentai-risk:{request.environment}:"
                f"{request.risk_policy.account_currency.upper()}"
            )
            session.execute(
                select(func.pg_advisory_xact_lock(func.hashtext(lock_key)))
            )

        account_state, ledger_issues = build_account_risk_state(
            session,
            environment=request.environment,
            policy=request.risk_policy,
            now=end,
        )
        matching_goals = session.scalars(
            select(IncomeGoal).where(
                IncomeGoal.is_active.is_(True),
                IncomeGoal.currency == request.risk_policy.account_currency.upper(),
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
    service = StrategyAnalysisService(
        risk_policy=request.risk_policy,
        risk_per_unit_resolver=risk_per_unit_resolver,
    )
    try:
        result = service.analyse(
            instruments=(instrument,),
            timeframe=timeframe,
            articles=(),
            events=(),
            candles=candles,
            quotes=(),
            account_state=account_state,
            goal_period=goal_period,
        )
    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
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
                    risk_currency=request.risk_policy.account_currency,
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
        evaluations.append(payload)
    return {
        "status": "success",
        "instrument": instrument,
        "timeframe": timeframe,
        "provider": provider_name,
        "environment": request.environment,
        "candles_received": len(candles),
        "evaluations": evaluations,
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
        "risk_per_unit_source": (
            "APP_CONFIGURED_RESOLVER_NOT_INDEPENDENTLY_VERIFIED"
            if risk_per_unit_resolver is not None
            else "NOT_CONFIGURED"
        ),
        "human_approval_required": True,
        "trade_created": False,
        "order_submitted": False,
        "execution_enabled": False,
    }
