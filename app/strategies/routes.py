"""Owner-protected, read-only strategy analysis endpoint."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from starlette import status

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.risk.manager import AccountRiskState, RiskPolicy
from app.strategies.service import StrategyAnalysisService

router = APIRouter(prefix="/api/v1/strategies", tags=["Strategies"])


class StrategyAnalysisRequest(BaseModel):
    """Explicit analysis inputs; account values are not treated as ledger data."""

    provider_name: str = Field(default="twelve_data", min_length=1, max_length=100)
    instrument: str = Field(min_length=3, max_length=30)
    timeframe: str = Field(default="1h", min_length=1, max_length=10)
    lookback_hours: int = Field(default=500, ge=1, le=8760)
    risk_policy: RiskPolicy
    account_state: AccountRiskState = Field(default_factory=AccountRiskState)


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
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Collect market candles and return proposals; never approves or executes."""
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
            account_state=request.account_state,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    evaluations = [_evaluation_payload(item) for item in result.evaluations]
    return {
        "status": "success",
        "instrument": instrument,
        "timeframe": timeframe,
        "provider": provider_name,
        "candles_received": len(candles),
        "evaluations": evaluations,
        "account_state_source": "REQUEST_SUPPLIED_NOT_LEDGER_VERIFIED",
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
