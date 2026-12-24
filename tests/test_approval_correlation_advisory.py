from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.approvals.service import create_review_request
from app.db.base import Base
from app.intelligence.context import EvidenceStatus, EvidenceType
from app.risk.manager import RiskAssessment
from app.strategies.contracts import (
    EvidenceReference,
    SignalDecision,
    StrategyHorizon,
    StrategySignal,
)


def test_review_request_preserves_portfolio_correlation_advisory():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    advisory = {
        "status": "AVAILABLE",
        "advisory_only": True,
        "comparisons": [{"level": "STRONG", "correlation": "0.88"}],
    }
    evidence = EvidenceReference(
        evidence_type=EvidenceType.MARKET_CANDLE,
        source="verified_test_feed",
        observed_at=datetime.now(UTC),
        verification_status=EvidenceStatus.VERIFIED,
        is_fresh=True,
        quality_score=Decimal("0.95"),
    )
    signal = StrategySignal(
        instrument="EUR/USD",
        timeframe="1h",
        horizon=StrategyHorizon.INTRADAY,
        strategy_name="test_strategy",
        strategy_version="1.0.0",
        decision=SignalDecision.BUY,
        rationale="Test proposal.",
        confidence=Decimal("0.8"),
        proposed_entry=Decimal("1.1000"),
        proposed_stop_loss=Decimal("1.0950"),
        proposed_take_profit=Decimal("1.1100"),
        evidence=(evidence,),
    )
    assessment = RiskAssessment(
        eligible_for_human_review=True,
        risk_budget=Decimal("1250"),
        risk_per_unit=Decimal("25"),
        position_size_units=Decimal("50"),
        reward_risk_ratio=Decimal("2"),
    )

    try:
        with Session(engine) as session:
            approval = create_review_request(
                session,
                signal=signal,
                risk_assessment=assessment,
                requested_by="ARGENTAI",
                environment="DEMO",
                risk_currency="USD",
                portfolio_correlation_advisory=advisory,
            )
            assert (
                approval.requested_action["portfolio_correlation_advisory"]
                == advisory
            )
            assert approval.requested_action["execution_enabled"] is False
    finally:
        engine.dispose()
