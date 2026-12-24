"""Owner-protected, environment-isolated goal and capital-ledger endpoints.

Goal evaluations derive realised P&L from closed journal trades in the same
environment, currency, and evaluation window. Unknown legacy environments
remain unassigned and cannot be included.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.session import get_db
from app.goals.models import CapitalMovement, GoalEvaluation, IncomeGoal
from app.goals.service import calculate_target_amount, evaluate_goal
from app.journal.models import Trade

router = APIRouter(prefix="/api/v1/goals", tags=["Goals and Capital"])

GoalPeriod = Literal["DAILY", "WEEKLY", "MONTHLY", "YEARLY"]
MovementType = Literal["DEPOSIT", "PROFIT_WITHDRAWAL", "CAPITAL_WITHDRAWAL"]
EnvironmentType = Literal["DEMO", "LIVE", "BACKTEST"]


class GoalCreateRequest(BaseModel):
    target_amount: Decimal | None = Field(default=None, gt=0)
    opening_capital: Decimal | None = Field(default=None, gt=0)
    target_rate: Decimal | None = Field(default=None, gt=0, le=10)
    currency: str = Field(default="UGX", min_length=3, max_length=3)
    environment: EnvironmentType
    period: GoalPeriod = "MONTHLY"
    effective_from: datetime
    supersedes_goal_id: UUID | None = None


class CapitalMovementCreateRequest(BaseModel):
    movement_type: MovementType
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="UGX", min_length=3, max_length=3)
    environment: EnvironmentType
    occurred_at: datetime
    reference: str | None = Field(default=None, max_length=150)
    notes: str | None = Field(default=None, max_length=2000)


class GoalEvaluationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_start: datetime
    period_end: datetime
    opening_capital: Decimal | None = Field(default=None, ge=0)


def _require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field_name} must include a timezone.",
        )


def _as_utc(value: datetime) -> datetime:
    """Normalize an aware timestamp to Argentai's canonical UTC timeline."""
    return value.astimezone(UTC)


def _calendar_period_end(period: str, start: datetime) -> datetime:
    """Return the exclusive UTC end for a calendar-aligned goal period."""
    if period == "DAILY":
        return start + timedelta(days=1)
    if period == "WEEKLY":
        return start + timedelta(days=7)
    if period == "MONTHLY":
        if start.month == 12:
            return start.replace(year=start.year + 1, month=1)
        return start.replace(month=start.month + 1)
    if period == "YEARLY":
        return start.replace(year=start.year + 1)
    raise HTTPException(status_code=422, detail="Unsupported goal period.")


def _validate_calendar_window(period: str, start: datetime, end: datetime) -> None:
    """Require a half-open calendar window aligned to UTC boundaries."""
    start_utc = _as_utc(start)
    end_utc = _as_utc(end)
    if start_utc.time() != datetime.min.time():
        raise HTTPException(
            status_code=422,
            detail="Goal periods must start at 00:00 UTC.",
        )
    if period == "WEEKLY" and start_utc.weekday() != 0:
        raise HTTPException(
            status_code=422,
            detail="WEEKLY goal periods must start on Monday UTC.",
        )
    if period == "MONTHLY" and start_utc.day != 1:
        raise HTTPException(
            status_code=422,
            detail="MONTHLY goal periods must start on day 1 UTC.",
        )
    if period == "YEARLY" and (start_utc.month, start_utc.day) != (1, 1):
        raise HTTPException(
            status_code=422,
            detail="YEARLY goal periods must start on January 1 UTC.",
        )
    if end_utc != _calendar_period_end(period, start_utc):
        raise HTTPException(
            status_code=422,
            detail=(
                f"{period} goal evaluations must cover exactly one UTC "
                "calendar period."
            ),
        )


def _stored_utc(value: datetime | None) -> datetime | None:
    """Normalize database timestamps, including SQLite's naive round-trips."""
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _goal_payload(goal: IncomeGoal) -> dict:
    return {
        "id": str(goal.id),
        "supersedes_goal_id": (
            str(goal.supersedes_goal_id) if goal.supersedes_goal_id else None
        ),
        "target_amount": str(goal.target_amount),
        "opening_capital": (
            str(goal.opening_capital) if goal.opening_capital is not None else None
        ),
        "target_rate": (
            str(goal.target_rate) if goal.target_rate is not None else None
        ),
        "currency": goal.currency,
        "environment": goal.environment,
        "period": goal.period,
        "effective_from": _stored_utc(goal.effective_from).isoformat(),
        "effective_until": (
            _stored_utc(goal.effective_until).isoformat() if goal.effective_until else None
        ),
        "is_active": goal.is_active,
        "created_at": goal.created_at.isoformat(),
    }


def _movement_payload(movement: CapitalMovement) -> dict:
    return {
        "id": str(movement.id),
        "movement_type": movement.movement_type,
        "amount": str(movement.amount),
        "currency": movement.currency,
        "environment": movement.environment,
        "occurred_at": _stored_utc(movement.occurred_at).isoformat(),
        "reference": movement.reference,
        "notes": movement.notes,
        "created_by": movement.created_by,
    }


def _evaluation_payload(item: GoalEvaluation) -> dict:
    return {
        "id": str(item.id),
        "goal_id": str(item.goal_id),
        "period_start": _stored_utc(item.period_start).isoformat(),
        "period_end": _stored_utc(item.period_end).isoformat(),
        "opening_capital": str(item.opening_capital),
        "target_amount": str(item.target_amount),
        "currency": item.currency,
        "environment": item.environment,
        "realized_pnl": str(item.realized_pnl),
        "deposits": str(item.deposits),
        "profit_withdrawals": str(item.profit_withdrawals),
        "capital_withdrawals": str(item.capital_withdrawals),
        "closing_capital": str(item.closing_capital),
        "target_met": item.target_met,
        "evaluated_at": _stored_utc(item.evaluated_at).isoformat(),
        "evaluated_by": item.evaluated_by,
        "realized_pnl_source": "CLOSED_JOURNAL_TRADES",
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_goal(
    request: GoalCreateRequest,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Create a goal; revisions supersede rather than overwrite history."""
    _require_aware(request.effective_from, "effective_from")
    effective_from = _as_utc(request.effective_from)
    currency = request.currency.strip().upper()
    if len(currency) != 3 or not currency.isalpha():
        raise HTTPException(status_code=422, detail="Currency must be a 3-letter code.")

    has_capital = request.opening_capital is not None
    has_rate = request.target_rate is not None
    if has_capital != has_rate:
        raise HTTPException(
            status_code=422,
            detail="opening_capital and target_rate must be supplied together.",
        )
    if has_capital:
        calculated_target = calculate_target_amount(
            request.opening_capital,
            request.target_rate,
        )
        if request.target_amount is not None and request.target_amount != calculated_target:
            raise HTTPException(
                status_code=422,
                detail="target_amount must match opening_capital multiplied by target_rate.",
            )
        target_amount = calculated_target
    elif request.target_amount is not None:
        target_amount = request.target_amount
    else:
        raise HTTPException(
            status_code=422,
            detail="Provide target_amount or both growth-basis fields.",
        )

    previous = None
    if request.supersedes_goal_id is not None:
        previous = session.scalar(
            select(IncomeGoal)
            .where(IncomeGoal.id == request.supersedes_goal_id)
            .with_for_update()
        )
        if previous is None:
            raise HTTPException(status_code=404, detail="Goal to supersede was not found.")
        if not previous.is_active:
            raise HTTPException(status_code=409, detail="Only an active goal can be superseded.")
        if (
            previous.currency != currency
            or previous.period != request.period
            or previous.environment != request.environment
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "A revised goal must keep the previous goal's currency, "
                    "environment, and period."
                ),
            )
        previous_effective_from = _stored_utc(previous.effective_from)
        if effective_from <= previous_effective_from:
            raise HTTPException(
                status_code=422,
                detail="A revised goal must start after the previous goal's effective_from.",
            )
        previous.is_active = False
        previous.effective_until = effective_from

    goal = IncomeGoal(
        supersedes_goal_id=request.supersedes_goal_id,
        target_amount=target_amount,
        opening_capital=request.opening_capital,
        target_rate=request.target_rate,
        currency=currency,
        environment=request.environment,
        period=request.period,
        effective_from=effective_from,
        is_active=True,
        created_by=owner.id,
    )
    session.add(goal)
    session.commit()
    session.refresh(goal)
    return {"status": "success", "goal": _goal_payload(goal)}


@router.get("")
def list_goals(
    active_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """List the owner's goal history, including superseded versions."""
    statement = select(IncomeGoal).order_by(IncomeGoal.effective_from.desc()).limit(limit)
    if active_only:
        statement = statement.where(IncomeGoal.is_active.is_(True))
    goals = session.scalars(statement).all()
    return {
        "status": "success",
        "count": len(goals),
        "goals": [_goal_payload(goal) for goal in goals],
    }


@router.post("/capital-movements", status_code=status.HTTP_201_CREATED)
def create_capital_movement(
    request: CapitalMovementCreateRequest,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Record a deposit or a separately classified withdrawal."""
    _require_aware(request.occurred_at, "occurred_at")
    currency = request.currency.strip().upper()
    if len(currency) != 3 or not currency.isalpha():
        raise HTTPException(status_code=422, detail="Currency must be a 3-letter code.")

    movement = CapitalMovement(
        movement_type=request.movement_type,
        amount=request.amount,
        currency=currency,
        environment=request.environment,
        occurred_at=_as_utc(request.occurred_at),
        created_by=owner.id,
        reference=request.reference,
        notes=request.notes,
    )
    session.add(movement)
    session.commit()
    session.refresh(movement)
    return {"status": "success", "movement": _movement_payload(movement)}


@router.get("/capital-movements")
def list_capital_movements(
    environment: EnvironmentType,
    currency: str = Query(default="UGX", min_length=3, max_length=3),
    period_start: datetime | None = None,
    period_end: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """List capital movements without mixing currencies."""
    if period_start is not None:
        _require_aware(period_start, "period_start")
    if period_end is not None:
        _require_aware(period_end, "period_end")
    if period_start is not None:
        period_start = _as_utc(period_start)
    if period_end is not None:
        period_end = _as_utc(period_end)
    if period_start is not None and period_end is not None and period_end <= period_start:
        raise HTTPException(status_code=422, detail="period_end must follow period_start.")

    statement = (
        select(CapitalMovement)
        .where(
            CapitalMovement.environment == environment,
            CapitalMovement.currency == currency.strip().upper(),
        )
        .order_by(CapitalMovement.occurred_at.desc())
        .limit(limit)
    )
    if period_start is not None:
        statement = statement.where(CapitalMovement.occurred_at >= period_start)
    if period_end is not None:
        statement = statement.where(CapitalMovement.occurred_at < period_end)
    movements = session.scalars(statement).all()
    return {
        "status": "success",
        "count": len(movements),
        "movements": [_movement_payload(item) for item in movements],
    }


@router.post("/{goal_id}/evaluations", status_code=status.HTTP_201_CREATED)
def create_goal_evaluation(
    goal_id: UUID,
    request: GoalEvaluationCreateRequest,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Snapshot a goal from same-environment closed trades and capital movements."""
    _require_aware(request.period_start, "period_start")
    _require_aware(request.period_end, "period_end")
    if request.period_end <= request.period_start:
        raise HTTPException(status_code=422, detail="period_end must follow period_start.")

    goal = session.get(IncomeGoal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal was not found.")

    period_start = _as_utc(request.period_start)
    period_end = _as_utc(request.period_end)
    _validate_calendar_window(goal.period, period_start, period_end)

    effective_from = _stored_utc(goal.effective_from)
    effective_until = _stored_utc(goal.effective_until)
    if period_start < effective_from or (
        effective_until is not None and period_end > effective_until
    ):
        raise HTTPException(
            status_code=409,
            detail="The complete evaluation period must fall within the goal's effective window.",
        )

    existing = session.scalar(
        select(GoalEvaluation).where(
            GoalEvaluation.goal_id == goal_id,
            GoalEvaluation.period_start == period_start,
            GoalEvaluation.period_end == period_end,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="An evaluation already exists for this goal and period.",
        )

    opening_capital = (
        request.opening_capital
        if request.opening_capital is not None
        else goal.opening_capital
    )
    if opening_capital is None:
        raise HTTPException(
            status_code=422,
            detail="opening_capital is required for goals without a growth basis.",
        )

    if goal.environment is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "This legacy goal has no verified environment; create a scoped "
                "goal before evaluating it."
            ),
        )

    movements = session.scalars(
        select(CapitalMovement).where(
            CapitalMovement.environment == goal.environment,
            CapitalMovement.currency == goal.currency,
            CapitalMovement.occurred_at >= period_start,
            CapitalMovement.occurred_at < period_end,
        )
    ).all()

    closed_trades = session.scalars(
        select(Trade).where(
            Trade.environment == goal.environment,
            Trade.status == "CLOSED",
        )
    ).all()

    realized_pnl = Decimal("0")
    for trade in closed_trades:
        if trade.closed_at is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "A closed trade in this environment has no closing timestamp; "
                    "goal evaluation was stopped."
                ),
            )
        closed_at = _stored_utc(trade.closed_at)
        if not (period_start <= closed_at < period_end):
            continue
        if trade.realized_pnl is None or not trade.pnl_currency:
            raise HTTPException(
                status_code=409,
                detail=(
                    "A closed trade in this environment and period has incomplete "
                    "P&L or currency data; goal evaluation was stopped."
                ),
            )
        if trade.pnl_currency.upper() == goal.currency:
            realized_pnl += Decimal(trade.realized_pnl)
    totals = {
        "DEPOSIT": Decimal("0"),
        "PROFIT_WITHDRAWAL": Decimal("0"),
        "CAPITAL_WITHDRAWAL": Decimal("0"),
    }
    for movement in movements:
        totals[movement.movement_type] += movement.amount

    try:
        result = evaluate_goal(
            opening_capital=opening_capital,
            target_amount=goal.target_amount,
            realized_pnl=realized_pnl,
            deposits=totals["DEPOSIT"],
            profit_withdrawals=totals["PROFIT_WITHDRAWAL"],
            capital_withdrawals=totals["CAPITAL_WITHDRAWAL"],
            period_start=period_start,
            period_end=period_end,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    evaluation = GoalEvaluation(
        goal_id=goal.id,
        period_start=period_start,
        period_end=period_end,
        opening_capital=result.opening_capital,
        target_amount=result.target_amount,
        currency=goal.currency,
        environment=goal.environment,
        realized_pnl=result.realized_pnl,
        deposits=result.deposits,
        profit_withdrawals=result.profit_withdrawals,
        capital_withdrawals=result.capital_withdrawals,
        closing_capital=result.closing_capital,
        target_met=result.target_met,
        evaluated_at=datetime.now(UTC),
        evaluated_by=owner.id,
    )
    session.add(evaluation)
    session.commit()
    session.refresh(evaluation)
    return {
        "status": "success",
        "evaluation": _evaluation_payload(evaluation),
    }


@router.get("/{goal_id}/evaluations")
def list_goal_evaluations(
    goal_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """List immutable evaluation snapshots for one goal."""
    if session.get(IncomeGoal, goal_id) is None:
        raise HTTPException(status_code=404, detail="Goal was not found.")
    evaluations = session.scalars(
        select(GoalEvaluation)
        .where(GoalEvaluation.goal_id == goal_id)
        .order_by(GoalEvaluation.evaluated_at.desc())
        .limit(limit)
    ).all()
    return {
        "status": "success",
        "count": len(evaluations),
        "evaluations": [_evaluation_payload(item) for item in evaluations],
    }
