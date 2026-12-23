"""Build a currency- and environment-scoped risk snapshot from journal and approvals."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.models import ApprovalRecord
from app.journal.models import Trade
from app.risk.manager import AccountRiskState, RiskPolicy

ZERO = Decimal("0")
ACTIVE_APPROVAL_STATUSES = ("PENDING", "APPROVED")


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
    """Calculate losses and reserved risk without converting currencies.

    Pending and approved-but-unconsumed proposals reserve both one position
    slot and their explicit risk budget until rejection, expiry, or journal
    trade creation consumes the approval.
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
    pending_count = 0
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

    approvals = session.scalars(
        select(ApprovalRecord).where(
            ApprovalRecord.action_type == "STRATEGY_PROPOSAL_REVIEW",
            ApprovalRecord.status.in_(ACTIVE_APPROVAL_STATUSES),
            ApprovalRecord.trade_id.is_(None),
        )
    ).all()
    for approval in approvals:
        action = approval.requested_action or {}
        proposal_environment = action.get("environment")
        if not proposal_environment:
            incomplete.append(f"ACTIVE_APPROVAL_MISSING_ENVIRONMENT:{approval.id}")
            continue
        if proposal_environment != environment:
            continue
        if approval.expires_at is None:
            incomplete.append(f"ACTIVE_APPROVAL_MISSING_EXPIRY:{approval.id}")
            continue
        if _as_utc(approval.expires_at) <= current:
            continue

        pending_count += 1
        proposal_currency = action.get("risk_currency")
        risk_value = action.get("risk_budget")
        if not proposal_currency or risk_value is None:
            incomplete.append(f"ACTIVE_APPROVAL_MISSING_RISK_RESERVATION:{approval.id}")
            continue
        try:
            proposal_risk = Decimal(str(risk_value))
        except (InvalidOperation, ValueError):
            incomplete.append(f"ACTIVE_APPROVAL_INVALID_RISK_RESERVATION:{approval.id}")
            continue
        if not proposal_risk.is_finite() or proposal_risk <= ZERO:
            incomplete.append(f"ACTIVE_APPROVAL_INVALID_RISK_RESERVATION:{approval.id}")
            continue
        if (
            not isinstance(proposal_currency, str)
            or len(proposal_currency) != 3
            or not proposal_currency.isascii()
            or not proposal_currency.isalpha()
        ):
            incomplete.append(f"ACTIVE_APPROVAL_INVALID_RISK_CURRENCY:{approval.id}")
            continue
        if proposal_currency.upper() == currency:
            reserved_risk += proposal_risk

    state = AccountRiskState(
        daily_loss=daily_loss,
        weekly_loss=weekly_loss,
        open_trades=open_count,
        pending_proposals=pending_count,
        open_risk_reserved=reserved_risk,
        ledger_complete=not incomplete,
    )
    return state, tuple(incomplete)
