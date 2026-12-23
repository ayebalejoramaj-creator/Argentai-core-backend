from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.approvals.models import ApprovalRecord
from app.approvals.service import (
    APPROVED,
    EXPIRED,
    PENDING,
    REJECTED,
    create_review_request,
    review_request,
)
from app.db.base import Base
from app.intelligence.context import EvidenceStatus, EvidenceType
from app.journal.models import Trade, TradeDecision
from app.risk.manager import RiskAssessment
from app.strategies.contracts import (
    EvidenceReference,
    SignalDecision,
    StrategyHorizon,
    StrategySignal,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db
    engine.dispose()


def make_signal() -> StrategySignal:
    evidence = EvidenceReference(
        evidence_type=EvidenceType.MARKET_CANDLE,
        source="verified_test_feed",
        observed_at=datetime.now(UTC),
        verification_status=EvidenceStatus.VERIFIED,
        is_fresh=True,
        quality_score=Decimal("0.95"),
    )
    return StrategySignal(
        instrument="EUR/USD",
        timeframe="1h",
        horizon=StrategyHorizon.INTRADAY,
        strategy_name="test_strategy",
        strategy_version="1.0.0",
        decision=SignalDecision.BUY,
        rationale="A test proposal supported by verified evidence.",
        confidence=Decimal("0.8"),
        proposed_entry=Decimal("1.1000"),
        proposed_stop_loss=Decimal("1.0950"),
        proposed_take_profit=Decimal("1.1100"),
        evidence=(evidence,),
    )


def make_assessment(*, eligible: bool = True) -> RiskAssessment:
    return RiskAssessment(
        eligible_for_human_review=eligible,
        risk_budget=Decimal("1250"),
        risk_per_unit=Decimal("25"),
        position_size_units=Decimal("50"),
        reward_risk_ratio=Decimal("2"),
    )


def test_create_review_request_persists_proposal_and_pending_request(session):
    approval = create_review_request(
        session,
        signal=make_signal(),
        risk_assessment=make_assessment(),
        requested_by="ARGENTAI",
        environment="DEMO",
        risk_currency="USD",
    )

    decision = session.get(TradeDecision, approval.decision_id)

    assert approval.status == PENDING
    assert approval.action_type == "STRATEGY_PROPOSAL_REVIEW"
    assert approval.requested_action["execution_enabled"] is False
    assert approval.requested_action["environment"] == "DEMO"
    assert approval.requested_action["risk_currency"] == "USD"
    assert decision is not None
    assert decision.instrument == "EUR/USD"
    assert decision.analysis_context["execution_enabled"] is False
    assert session.scalar(select(func.count()).select_from(Trade)) == 0


def test_ineligible_proposal_cannot_create_review_request(session):
    with pytest.raises(ValueError, match="failed risk checks"):
        create_review_request(
            session,
            signal=make_signal(),
            risk_assessment=make_assessment(eligible=False),
            requested_by="ARGENTAI",
            environment="DEMO",
            risk_currency="USD",
        )

    assert session.scalar(select(func.count()).select_from(TradeDecision)) == 0
    assert session.scalar(select(func.count()).select_from(ApprovalRecord)) == 0


def test_human_approval_records_decision_without_creating_trade(session):
    approval = create_review_request(
        session,
        signal=make_signal(),
        risk_assessment=make_assessment(),
        requested_by="ARGENTAI",
        environment="DEMO",
        risk_currency="USD",
    )

    reviewed = review_request(
        session,
        approval_id=approval.id,
        approve=True,
        reviewed_by="ACCOUNT_OWNER",
        review_reason="I have reviewed the proposal.",
    )

    assert reviewed.status == APPROVED
    assert reviewed.reviewed_by == "ACCOUNT_OWNER"
    assert reviewed.reviewed_at is not None
    assert session.scalar(select(func.count()).select_from(Trade)) == 0


def test_rejection_requires_reason(session):
    approval = create_review_request(
        session,
        signal=make_signal(),
        risk_assessment=make_assessment(),
        requested_by="ARGENTAI",
        environment="DEMO",
        risk_currency="USD",
    )

    with pytest.raises(ValueError, match="reason is required"):
        review_request(
            session,
            approval_id=approval.id,
            approve=False,
            reviewed_by="ACCOUNT_OWNER",
        )


def test_rejection_is_recorded(session):
    approval = create_review_request(
        session,
        signal=make_signal(),
        risk_assessment=make_assessment(),
        requested_by="ARGENTAI",
        environment="DEMO",
        risk_currency="USD",
    )

    reviewed = review_request(
        session,
        approval_id=approval.id,
        approve=False,
        reviewed_by="ACCOUNT_OWNER",
        review_reason="The setup does not fit my plan.",
    )

    assert reviewed.status == REJECTED
    assert reviewed.review_reason == "The setup does not fit my plan."


def test_expired_request_cannot_be_approved(session):
    approval = create_review_request(
        session,
        signal=make_signal(),
        risk_assessment=make_assessment(),
        requested_by="ARGENTAI",
        environment="DEMO",
        risk_currency="USD",
    )
    approval.expires_at = datetime.now(UTC) - timedelta(seconds=1)

    reviewed = review_request(
        session,
        approval_id=approval.id,
        approve=True,
        reviewed_by="ACCOUNT_OWNER",
    )

    assert reviewed.status == EXPIRED
    assert reviewed.reviewed_by == "SYSTEM"


def test_review_request_cannot_be_reviewed_twice(session):
    approval = create_review_request(
        session,
        signal=make_signal(),
        risk_assessment=make_assessment(),
        requested_by="ARGENTAI",
        environment="DEMO",
        risk_currency="USD",
    )
    review_request(
        session,
        approval_id=approval.id,
        approve=True,
        reviewed_by="ACCOUNT_OWNER",
    )

    with pytest.raises(ValueError, match="Only pending"):
        review_request(
            session,
            approval_id=approval.id,
            approve=False,
            reviewed_by="ACCOUNT_OWNER",
            review_reason="Changed my mind.",
        )
