"""Owner-protected persistent trade journal API.

These endpoints write journal records only. They never submit, amend, or
execute broker orders. Trade P&L is stored as reported and is not used by
goal evaluation until a currency-aware aggregation contract exists.
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.models import ApprovalRecord
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.session import get_db
from app.journal.models import Trade, TradeDecision, TradeEvent
from app.journal.performance import aggregate_trade_performance

router = APIRouter(prefix="/api/v1/journal", tags=["Trade Journal"])

DecisionType = Literal["BUY", "SELL", "NO_TRADE", "HOLD"]
EnvironmentType = Literal["DEMO", "LIVE", "BACKTEST"]
TradeSide = Literal["LONG", "SHORT"]
TradeStatus = Literal["PLANNED", "OPEN", "CLOSED", "CANCELLED"]
ApprovalStatus = Literal["PENDING", "APPROVED", "REJECTED", "NOT_REQUIRED"]


class DecisionCreateRequest(BaseModel):
    instrument: str = Field(min_length=3, max_length=50)
    market: str = Field(min_length=1, max_length=50)
    timeframe: str = Field(min_length=1, max_length=30)
    strategy_name: str = Field(min_length=1, max_length=100)
    strategy_version: str = Field(min_length=1, max_length=50)
    decision: DecisionType
    rationale: str = Field(min_length=1, max_length=10000)
    confidence_score: Decimal | None = Field(default=None, ge=0, le=1)
    proposed_entry: Decimal | None = Field(default=None, gt=0)
    proposed_stop_loss: Decimal | None = Field(default=None, gt=0)
    proposed_take_profit: Decimal | None = Field(default=None, gt=0)
    analysis_context: dict[str, Any] = Field(default_factory=dict)


class TradeCreateRequest(BaseModel):
    approval_id: UUID | None = None
    decision_id: UUID | None = None
    instrument: str = Field(min_length=3, max_length=50)
    market: str = Field(min_length=1, max_length=50)
    timeframe: str = Field(min_length=1, max_length=30)
    strategy_name: str = Field(min_length=1, max_length=100)
    strategy_version: str = Field(min_length=1, max_length=50)
    environment: EnvironmentType
    side: TradeSide
    status: TradeStatus
    entry_price: Decimal | None = Field(default=None, gt=0)
    exit_price: Decimal | None = Field(default=None, gt=0)
    stop_loss: Decimal | None = Field(default=None, gt=0)
    take_profit: Decimal | None = Field(default=None, gt=0)
    position_size: Decimal | None = Field(default=None, gt=0)
    planned_risk_amount: Decimal | None = Field(default=None, gt=0)
    risk_currency: str | None = Field(default=None, min_length=3, max_length=3)
    realized_pnl: Decimal | None = None
    pnl_currency: str | None = Field(default=None, min_length=3, max_length=3)
    result_r: Decimal | None = None
    approval_status: ApprovalStatus = "NOT_REQUIRED"
    opened_at: datetime | None = None
    closed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_trade_timeline(self):
        for field_name in ("opened_at", "closed_at"):
            value = getattr(self, field_name)
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"{field_name} must include a timezone.")
        if self.status == "CLOSED" and self.closed_at is None:
            raise ValueError("A closed journal trade requires closed_at.")
        if self.closed_at is not None and self.opened_at is not None:
            if self.closed_at < self.opened_at:
                raise ValueError("closed_at cannot precede opened_at.")
        if self.status == "CLOSED" and self.exit_price is None:
            raise ValueError("A closed journal trade requires exit_price.")
        if self.realized_pnl is not None and self.pnl_currency is None:
            raise ValueError("pnl_currency is required when realized_pnl is supplied.")
        if self.planned_risk_amount is not None and self.risk_currency is None:
            raise ValueError(
                "risk_currency is required when planned_risk_amount is supplied."
            )
        if self.risk_currency is not None and not (
            self.risk_currency.isascii() and self.risk_currency.isalpha()
        ):
            raise ValueError("risk_currency must contain three ASCII letters.")
        if self.pnl_currency is not None and not (
            self.pnl_currency.isascii() and self.pnl_currency.isalpha()
        ):
            raise ValueError("pnl_currency must contain three ASCII letters.")
        return self


class TradeEventCreateRequest(BaseModel):
    event_type: str = Field(min_length=1, max_length=50)
    description: str = Field(min_length=1, max_length=5000)
    event_data: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime | None = None

    @model_validator(mode="after")
    def validate_occurred_at(self):
        if self.occurred_at is not None:
            if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
                raise ValueError("occurred_at must include a timezone.")
        return self


def _decision_payload(item: TradeDecision) -> dict:
    return {
        "id": str(item.id),
        "instrument": item.instrument,
        "market": item.market,
        "timeframe": item.timeframe,
        "strategy_name": item.strategy_name,
        "strategy_version": item.strategy_version,
        "decision": item.decision,
        "rationale": item.rationale,
        "confidence_score": (
            str(item.confidence_score) if item.confidence_score is not None else None
        ),
        "proposed_entry": (
            str(item.proposed_entry) if item.proposed_entry is not None else None
        ),
        "proposed_stop_loss": (
            str(item.proposed_stop_loss)
            if item.proposed_stop_loss is not None
            else None
        ),
        "proposed_take_profit": (
            str(item.proposed_take_profit)
            if item.proposed_take_profit is not None
            else None
        ),
        "analysis_context": item.analysis_context,
        "created_at": item.created_at.isoformat(),
    }


def _trade_payload(item: Trade) -> dict:
    numeric_fields = (
        "entry_price",
        "exit_price",
        "stop_loss",
        "take_profit",
        "position_size",
        "planned_risk_amount",
        "realized_pnl",
        "result_r",
    )
    payload = {
        "id": str(item.id),
        "decision_id": str(item.decision_id) if item.decision_id else None,
        "instrument": item.instrument,
        "market": item.market,
        "timeframe": item.timeframe,
        "strategy_name": item.strategy_name,
        "strategy_version": item.strategy_version,
        "environment": item.environment,
        "side": item.side,
        "status": item.status,
        "approval_status": item.approval_status,
        "pnl_currency": item.pnl_currency,
        "risk_currency": item.risk_currency,
        "opened_at": item.opened_at.isoformat() if item.opened_at else None,
        "closed_at": item.closed_at.isoformat() if item.closed_at else None,
        "created_at": item.created_at.isoformat(),
        "journal_only": True,
        "broker_order_submitted": False,
    }
    payload.update({
        name: str(getattr(item, name)) if getattr(item, name) is not None else None
        for name in numeric_fields
    })
    return payload


def _event_payload(item: TradeEvent) -> dict:
    return {
        "id": str(item.id),
        "trade_id": str(item.trade_id),
        "event_type": item.event_type,
        "description": item.description,
        "event_data": item.event_data,
        "occurred_at": item.occurred_at.isoformat(),
    }


@router.post("/decisions", status_code=status.HTTP_201_CREATED)
def create_decision(
    request: DecisionCreateRequest,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Persist a strategy decision, including NO_TRADE and rejected ideas."""
    decision = TradeDecision(
        instrument=request.instrument.strip().upper(),
        market=request.market.strip().upper(),
        timeframe=request.timeframe.strip().lower(),
        strategy_name=request.strategy_name.strip(),
        strategy_version=request.strategy_version.strip(),
        decision=request.decision,
        rationale=request.rationale.strip(),
        confidence_score=request.confidence_score,
        proposed_entry=request.proposed_entry,
        proposed_stop_loss=request.proposed_stop_loss,
        proposed_take_profit=request.proposed_take_profit,
        analysis_context=request.analysis_context,
    )
    session.add(decision)
    session.commit()
    session.refresh(decision)
    return {"status": "success", "decision": _decision_payload(decision)}


@router.get("/decisions")
def list_decisions(
    instrument: str | None = Query(default=None, min_length=3, max_length=50),
    decision: DecisionType | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """List historical decisions without removing NO_TRADE records."""
    statement = select(TradeDecision).order_by(TradeDecision.created_at.desc())
    if instrument:
        statement = statement.where(
            TradeDecision.instrument == instrument.strip().upper()
        )
    if decision:
        statement = statement.where(TradeDecision.decision == decision)
    items = session.scalars(statement.limit(limit)).all()
    return {
        "status": "success",
        "count": len(items),
        "decisions": [_decision_payload(item) for item in items],
    }


@router.post("/trades", status_code=status.HTTP_201_CREATED)
def create_trade_record(
    request: TradeCreateRequest,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Persist a trade journal record only; never send a broker order."""
    if request.decision_id is not None:
        decision = session.get(TradeDecision, request.decision_id)
        if decision is None:
            raise HTTPException(status_code=404, detail="Linked decision was not found.")

    linked_approval = None
    if request.approval_id is not None:
        linked_approval = session.scalar(
            select(ApprovalRecord)
            .where(ApprovalRecord.id == request.approval_id)
            .with_for_update()
        )
        if linked_approval is None:
            raise HTTPException(status_code=404, detail="Linked approval was not found.")
        action = linked_approval.requested_action or {}
        approved_decision = (
            session.get(TradeDecision, linked_approval.decision_id)
            if linked_approval.decision_id is not None
            else None
        )
        expected_side = {"BUY": "LONG", "SELL": "SHORT"}.get(action.get("decision"))
        try:
            expected_risk = Decimal(str(action.get("risk_budget")))
            expected_size = Decimal(str(action.get("position_size_units")))
        except Exception:
            raise HTTPException(status_code=409, detail="Approval reservation is incomplete.")
        if (
            linked_approval.status != "APPROVED"
            or linked_approval.trade_id is not None
            or linked_approval.has_expired
            or request.approval_status != "APPROVED"
            or request.status not in ("OPEN", "CLOSED")
            or linked_approval.decision_id != request.decision_id
            or approved_decision is None
            or approved_decision.strategy_name != request.strategy_name.strip()
            or approved_decision.strategy_version != request.strategy_version.strip()
            or approved_decision.timeframe != request.timeframe.strip().lower()
            or approved_decision.proposed_entry != request.entry_price
            or approved_decision.proposed_stop_loss != request.stop_loss
            or approved_decision.proposed_take_profit != request.take_profit
            or action.get("environment") != request.environment
            or action.get("instrument") != request.instrument.strip().upper()
            or expected_side != request.side
            or request.planned_risk_amount != expected_risk
            or not request.risk_currency
            or action.get("risk_currency") != request.risk_currency.strip().upper()
            or request.position_size != expected_size
        ):
            raise HTTPException(
                status_code=409,
                detail="Journal trade does not match an unused, approved, unexpired reservation.",
            )

    if request.approval_status == "REJECTED" and request.status in ("OPEN", "CLOSED"):
        raise HTTPException(
            status_code=422,
            detail="A rejected proposal cannot be recorded as an opened or closed trade.",
        )

    trade = Trade(
        decision_id=request.decision_id,
        instrument=request.instrument.strip().upper(),
        market=request.market.strip().upper(),
        timeframe=request.timeframe.strip().lower(),
        strategy_name=request.strategy_name.strip(),
        strategy_version=request.strategy_version.strip(),
        environment=request.environment,
        side=request.side,
        status=request.status,
        entry_price=request.entry_price,
        exit_price=request.exit_price,
        stop_loss=request.stop_loss,
        take_profit=request.take_profit,
        position_size=request.position_size,
        planned_risk_amount=request.planned_risk_amount,
        risk_currency=(request.risk_currency.upper() if request.risk_currency else None),
        realized_pnl=request.realized_pnl,
        pnl_currency=(request.pnl_currency.upper() if request.pnl_currency else None),
        result_r=request.result_r,
        approval_status=request.approval_status,
        opened_at=request.opened_at,
        closed_at=request.closed_at,
    )
    session.add(trade)
    session.flush()
    if linked_approval is not None:
        linked_approval.trade_id = trade.id
    session.add(
        TradeEvent(
            trade_id=trade.id,
            event_type="JOURNAL_RECORD_CREATED",
            description="Trade journal record created by the owner.",
            event_data={"environment": request.environment, "status": request.status},
            occurred_at=datetime.now(UTC),
        )
    )
    session.commit()
    session.refresh(trade)
    return {
        "status": "success",
        "trade": _trade_payload(trade),
        "execution_enabled": False,
    }


@router.get("/trades")
def list_trade_records(
    environment: EnvironmentType | None = None,
    trade_status: TradeStatus | None = Query(default=None, alias="status"),
    instrument: str | None = Query(default=None, min_length=3, max_length=50),
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """List demo, live, and backtest records with their environment retained."""
    statement = select(Trade).order_by(Trade.created_at.desc())
    if environment:
        statement = statement.where(Trade.environment == environment)
    if trade_status:
        statement = statement.where(Trade.status == trade_status)
    if instrument:
        statement = statement.where(Trade.instrument == instrument.strip().upper())
    items = session.scalars(statement.limit(limit)).all()
    return {
        "status": "success",
        "count": len(items),
        "trades": [_trade_payload(item) for item in items],
    }


@router.post("/trades/{trade_id}/events", status_code=status.HTTP_201_CREATED)
def append_trade_event(
    trade_id: UUID,
    request: TradeEventCreateRequest,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Append an auditable event; existing journal events are never edited."""
    trade = session.get(Trade, trade_id)
    if trade is None:
        raise HTTPException(status_code=404, detail="Trade journal record was not found.")
    event = TradeEvent(
        trade_id=trade_id,
        event_type=request.event_type.strip().upper(),
        description=request.description.strip(),
        event_data=request.event_data,
        occurred_at=request.occurred_at or datetime.now(UTC),
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return {"status": "success", "event": _event_payload(event)}


@router.get("/trades/{trade_id}/events")
def list_trade_events(
    trade_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Read the append-only event history for a journal trade."""
    if session.get(Trade, trade_id) is None:
        raise HTTPException(status_code=404, detail="Trade journal record was not found.")
    items = session.scalars(
        select(TradeEvent)
        .where(TradeEvent.trade_id == trade_id)
        .order_by(TradeEvent.occurred_at.asc())
        .limit(limit)
    ).all()
    return {
        "status": "success",
        "count": len(items),
        "events": [_event_payload(item) for item in items],
    }

@router.get("/performance")
def get_journal_performance(
    environment: EnvironmentType | None = None,
    currency: str | None = Query(
        default=None,
        min_length=3,
        max_length=3,
        pattern="^[A-Za-z]{3}$",
    ),
    strategy_name: str | None = Query(default=None, min_length=1, max_length=100),
    strategy_version: str | None = Query(default=None, min_length=1, max_length=50),
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Summarize closed journal outcomes without mixing currencies or environments."""
    statement = select(Trade).where(Trade.status == "CLOSED")
    if environment:
        statement = statement.where(Trade.environment == environment)
    if strategy_name:
        statement = statement.where(Trade.strategy_name == strategy_name.strip())
    if strategy_version:
        statement = statement.where(Trade.strategy_version == strategy_version.strip())

    trades = session.scalars(statement).all()
    result = aggregate_trade_performance(trades)

    summaries = result["summaries"]
    if currency:
        requested_currency = currency.upper()
        summaries = [
            item for item in summaries if item["currency"] == requested_currency
        ]

    serialized_summaries = [
        {
            **item,
            "win_rate": str(item["win_rate"]),
            "net_realized_pnl": str(item["net_realized_pnl"]),
            "gross_profit": str(item["gross_profit"]),
            "gross_loss": str(item["gross_loss"]),
            "profit_factor": (
                str(item["profit_factor"])
                if item["profit_factor"] is not None
                else None
            ),
            "average_r": (
                str(item["average_r"]) if item["average_r"] is not None else None
            ),
        }
        for item in summaries
    ]

    return {
        "status": "success",
        "count": len(serialized_summaries),
        "summaries": serialized_summaries,
        "data_quality": result["data_quality"],
        "currency_conversion": result["currency_conversion"],
        "filters": {
            "environment": environment,
            "currency": currency.upper() if currency else None,
            "strategy_name": strategy_name.strip() if strategy_name else None,
            "strategy_version": (
                strategy_version.strip() if strategy_version else None
            ),
        },
    }
