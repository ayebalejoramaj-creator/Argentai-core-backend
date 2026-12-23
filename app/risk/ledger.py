"""Build a currency- and environment-scoped risk snapshot from the journal."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.journal.models import Trade
from app.risk.manager import AccountRiskState, RiskPolicy

ZERO = Decimal("0")


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def build_account_risk_state(
    session: Session,
    *,
    environment: str,
    policy: RiskPolicy,
    now: datetime | None = None,
) -> tuple[AccountRiskState, tuple[str, ...]]:
    """Calculate current losses and open risk without converting currencies.

    Any relevant record whose currency or amount is missing makes the snapshot
    incomplete. Callers must fail closed rather than infer a currency.
    """
    current = _as_utc(now or datetime.now(UTC))
    day_start = datetime.combine(current.date(), time.min, tzinfo=UTC)
    week_start = day_start - timedelta(days=current.weekday())
    currency = policy.account_currency.upper()

    trades = session.scalars(
        select(Trade).where(
            Trade.environment == environment,
            Trade.status.in_(("OPEN", "CLOSED")),
        )
    ).all()

    open_count = 0
    reserved_risk = ZERO
    daily_loss = ZERO
    weekly_loss = ZERO
    incomplete: list[str] = []

    for trade in trades:
        if trade.status == "OPEN":
            open_count += 1
            if trade.planned_risk_amount is None or not trade.risk_currency:
                incomplete.append(f"OPEN_TRADE_MISSING_RISK_CURRENCY_OR_AMOUNT:{trade.id}")
                continue
            if trade.planned_risk_amount <= ZERO:
                incomplete.append(f"OPEN_TRADE_INVALID_PLANNED_RISK:{trade.id}")
                continue
            if trade.risk_currency.upper() == currency:
                reserved_risk += Decimal(trade.planned_risk_amount)
            continue

        if trade.closed_at is None:
            incomplete.append(f"CLOSED_TRADE_MISSING_CLOSED_AT:{trade.id}")
            continue
        closed_at = _as_utc(trade.closed_at)
        if closed_at < week_start or closed_at > current:
            continue
        if trade.realized_pnl is None or not trade.pnl_currency:
            incomplete.append(f"RECENT_CLOSED_TRADE_MISSING_PNL_CURRENCY_OR_AMOUNT:{trade.id}")
            continue
        if trade.pnl_currency.upper() != currency:
            continue
        pnl = Decimal(trade.realized_pnl)
        if pnl < ZERO:
            loss = abs(pnl)
            weekly_loss += loss
            if closed_at >= day_start:
                daily_loss += loss

    state = AccountRiskState(
        daily_loss=daily_loss,
        weekly_loss=weekly_loss,
        open_trades=open_count,
        open_risk_reserved=reserved_risk,
        ledger_complete=not incomplete,
    )
    return state, tuple(incomplete)
