"""Persist human review decisions for strategy proposals.

An approval records a person's decision about a proposal only. It never
creates a trade, sends an order, or grants broker execution permission.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.models import ApprovalRecord
from app.journal.models import TradeDecision
from app.risk.manager import RiskAssessment
from app.strategies.contracts import SignalDecision, StrategySignal

PENDING = "PENDING"
APPROVED = "APPROVED"
REJECTED = "REJECTED"
EXPIRED = "EXPIRED"


def create_review_request(
    session: Session,
    *,
    signal: StrategySignal,
    risk_assessment: RiskAssessment,
    requested_by: str,
    environment: str,
    risk_currency: str,
    portfolio_correlation_advisory: dict | None = None,
    expires_in: timedelta = timedelta(minutes=15),
) -> ApprovalRecord:
    """Save an eligible proposal and create a time-limited review request."""
    requester = requested_by.strip()
    if not requester or len(requester) > 100:
        raise ValueError("A valid requester identity is required.")
    if expires_in <= timedelta(0):
        raise ValueError("Review-request expiry must be in the future.")
    if environment not in {"DEMO", "LIVE", "BACKTEST"}:
        raise ValueError("A valid proposal environment is required.")
    normalized_currency = risk_currency.strip().upper()
    if (
        len(normalized_currency) != 3
        or not normalized_currency.isascii()
        or not normalized_currency.isalpha()
    ):
        raise ValueError("A valid risk reservation currency is required.")
    if signal.decision == SignalDecision.NO_TRADE:
        raise ValueError("NO_TRADE signals cannot be submitted for review.")
    if not risk_assessment.eligible_for_human_review:
        raise ValueError("A proposal that failed risk checks cannot be submitted.")
    if risk_assessment.position_size_units is None or risk_assessment.position_size_units <= 0:
        raise ValueError("A positive calculated position size is required for review.")
    if risk_assessment.risk_budget <= 0:
        raise ValueError("A positive risk reservation is required for review.")

    decision = TradeDecision(
        instrument=signal.instrument,
        market="UNSPECIFIED",
        timeframe=signal.timeframe,
        strategy_name=signal.strategy_name,
        strategy_version=signal.strategy_version,
        decision=signal.decision.value,
        rationale=signal.rationale,
        confidence_score=signal.confidence,
        proposed_entry=signal.proposed_entry,
        proposed_stop_loss=signal.proposed_stop_loss,
        proposed_take_profit=signal.proposed_take_profit,
        analysis_context={
            "horizon": signal.horizon.value,
            "generated_at": signal.generated_at.isoformat(),
            "evidence": [
                item.model_dump(mode="json") for item in signal.evidence
            ],
            "risk_assessment": risk_assessment.model_dump(mode="json"),
            "execution_enabled": False,
        },
    )
    session.add(decision)
    session.flush()

    requested_action = {
        "action": "REVIEW_PROPOSAL_ONLY",
        "instrument": signal.instrument,
        "decision": signal.decision.value,
        "environment": environment,
        "risk_currency": normalized_currency,
        "position_size_units": str(risk_assessment.position_size_units),
        "risk_budget": str(risk_assessment.risk_budget),
        "reward_risk_ratio": (
            str(risk_assessment.reward_risk_ratio)
            if risk_assessment.reward_risk_ratio is not None
            else None
        ),
        "warnings": [warning.value for warning in risk_assessment.warnings],
        "execution_enabled": False,
    }
    if portfolio_correlation_advisory is not None:
        requested_action["portfolio_correlation_advisory"] = (
            portfolio_correlation_advisory
        )

    approval = ApprovalRecord(
        decision_id=decision.id,
        action_type="STRATEGY_PROPOSAL_REVIEW",
        status=PENDING,
        requested_action=requested_action,
        request_reason=signal.rationale,
        requested_by=requester,
        expires_at=datetime.now(UTC) + expires_in,
    )
    session.add(approval)
    session.flush()
    return approval


def review_request(
    session: Session,
    *,
    approval_id: UUID,
    approve: bool,
    reviewed_by: str,
    review_reason: str | None = None,
) -> ApprovalRecord:
    """Record a human decision; approval does not execute or create a trade."""
    reviewer = reviewed_by.strip()
    if not reviewer or len(reviewer) > 100:
        raise ValueError("A valid reviewer identity is required.")

    reason = review_reason.strip() if review_reason else None
    if not approve and not reason:
        raise ValueError("A reason is required when rejecting a proposal.")

    approval = session.scalar(
        select(ApprovalRecord)
        .where(ApprovalRecord.id == approval_id)
        .with_for_update()
    )
    if approval is None:
        raise LookupError("Review request was not found.")
    if approval.status != PENDING:
        raise ValueError("Only pending review requests can be reviewed.")

    now = datetime.now(UTC)
    if approval.has_expired:
        approval.status = EXPIRED
        approval.reviewed_at = now
        approval.reviewed_by = "SYSTEM"
        approval.review_reason = "Review request expired before a decision."
        session.flush()
        return approval

    approval.status = APPROVED if approve else REJECTED
    approval.reviewed_by = reviewer
    approval.review_reason = reason
    approval.reviewed_at = now
    session.flush()
    return approval
