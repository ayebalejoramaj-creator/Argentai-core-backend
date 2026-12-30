from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.approvals.models import ApprovalRecord
from app.db.base import Base
from app.journal.models import Trade
from app.risk.ledger import build_account_risk_state
from app.risk.manager import RiskPolicy


def _policy():
    return RiskPolicy(
        account_currency="USD",
        capital=Decimal("10000"),
        risk_per_trade=Decimal("25"),
        daily_loss_limit=Decimal("100"),
        weekly_loss_limit=Decimal("300"),
        max_open_trades=2,
        minimum_reward_risk=Decimal("2"),
    )


def _trade(**overrides):
    values = {
        "instrument": "EUR/USD",
        "market": "FOREX",
        "timeframe": "1h",
        "strategy_name": "Trend Pullback",
        "strategy_version": "1.0",
        "environment": "DEMO",
        "side": "LONG",
        "status": "OPEN",
    }
    values.update(overrides)
    return Trade(**values)


def test_ledger_separates_currency_and_environment_and_counts_open_positions():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)

    with Session(engine) as session:
        session.add_all(
            [
                _trade(
                    status="OPEN",
                    planned_risk_amount=Decimal("15"),
                    risk_currency="USD",
                ),
                _trade(
                    status="OPEN",
                    planned_risk_amount=Decimal("40"),
                    risk_currency="UGX",
                ),
                _trade(
                    status="CLOSED",
                    realized_pnl=Decimal("-20"),
                    pnl_currency="USD",
                    opened_at=now - timedelta(hours=3),
                    closed_at=now - timedelta(hours=1),
                ),
                _trade(
                    status="CLOSED",
                    realized_pnl=Decimal("-90"),
                    pnl_currency="USD",
                    environment="LIVE",
                    opened_at=now - timedelta(hours=3),
                    closed_at=now - timedelta(hours=1),
                ),
                _trade(
                    status="CLOSED",
                    realized_pnl=Decimal("-50"),
                    pnl_currency="UGX",
                    opened_at=now - timedelta(hours=3),
                    closed_at=now - timedelta(hours=1),
                ),
            ]
        )
        session.commit()

        state, issues = build_account_risk_state(
            session,
            environment="DEMO",
            policy=_policy(),
            now=now,
        )

    engine.dispose()
    assert state.daily_loss == Decimal("20")
    assert state.weekly_loss == Decimal("20")
    assert state.open_trades == 2
    assert state.open_risk_reserved == Decimal("15")
    assert state.instrument_open_positions == {"EUR/USD": 2}
    assert state.instrument_risk_reserved == {"EUR/USD": Decimal("15")}
    assert state.ledger_complete is False
    assert any("OPEN_TRADE_RISK_CURRENCY_MISMATCH" in issue for issue in issues)
    assert any("RECENT_CLOSED_TRADE_PNL_CURRENCY_MISMATCH" in issue for issue in issues)


def test_ledger_fails_closed_when_open_trade_risk_currency_is_missing():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(_trade(planned_risk_amount=Decimal("12"), risk_currency=None))
        session.commit()
        state, issues = build_account_risk_state(
            session,
            environment="DEMO",
            policy=_policy(),
            now=datetime(2026, 12, 24, 12, tzinfo=UTC),
        )

    engine.dispose()
    assert state.open_trades == 1
    assert state.ledger_complete is False
    assert any("OPEN_TRADE_MISSING_RISK_CURRENCY_OR_AMOUNT" in issue for issue in issues)


def test_ledger_fails_closed_for_recent_closed_trade_missing_pnl_currency():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)

    with Session(engine) as session:
        session.add(
            _trade(
                status="CLOSED",
                realized_pnl=Decimal("-12"),
                pnl_currency=None,
                opened_at=now - timedelta(hours=3),
                closed_at=now - timedelta(hours=1),
            )
        )
        session.commit()
        state, issues = build_account_risk_state(
            session,
            environment="DEMO",
            policy=_policy(),
            now=now,
        )

    engine.dispose()
    assert state.ledger_complete is False
    assert any("RECENT_CLOSED_TRADE_MISSING_PNL_CURRENCY_OR_AMOUNT" in issue for issue in issues)


def test_risk_manager_rejects_incomplete_ledger_snapshot():
    from app.intelligence.context import EvidenceStatus, EvidenceType
    from app.risk.manager import (
        AccountRiskState,
        CentralRiskManager,
        RiskRejection,
    )
    from app.strategies.contracts import (
        EvidenceReference,
        SignalDecision,
        StrategyHorizon,
        StrategySignal,
    )

    signal = StrategySignal(
        instrument="EURUSD",
        timeframe="1h",
        horizon=StrategyHorizon.INTRADAY,
        strategy_name="Trend Pullback",
        strategy_version="1.0",
        decision=SignalDecision.BUY,
        rationale="Test proposal",
        confidence=Decimal("0.8"),
        proposed_entry=Decimal("1.1"),
        proposed_stop_loss=Decimal("1.09"),
        proposed_take_profit=Decimal("1.12"),
        evidence=(
            EvidenceReference(
                evidence_type=EvidenceType.MARKET_CANDLE,
                source="test",
                observed_at=datetime.now(UTC),
                verification_status=EvidenceStatus.VERIFIED,
                is_fresh=True,
                quality_score=Decimal("1"),
            ),
        ),
    )
    result = CentralRiskManager(_policy()).assess(
        signal,
        AccountRiskState(ledger_complete=False),
        risk_per_unit=Decimal("1"),
    )

    assert result.eligible_for_human_review is False
    assert RiskRejection.ACCOUNT_LEDGER_INCOMPLETE in result.rejection_reasons



def test_ledger_counts_active_approval_reservations_and_ignores_other_scopes():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)

    with Session(engine) as session:
        session.add_all(
            [
                ApprovalRecord(
                    action_type="STRATEGY_PROPOSAL_REVIEW",
                    status="PENDING",
                    requested_action={
                        "environment": "DEMO",
                        "risk_currency": "USD",
                        "risk_budget": "20",
                        "instrument": "EUR/USD",
                    },
                    request_reason="Pending proposal",
                    requested_by="ARGENTAI",
                    expires_at=now + timedelta(minutes=10),
                ),
                ApprovalRecord(
                    action_type="STRATEGY_PROPOSAL_REVIEW",
                    status="APPROVED",
                    requested_action={
                        "environment": "DEMO",
                        "risk_currency": "UGX",
                        "risk_budget": "500",
                        "instrument": "GBP/USD",
                    },
                    request_reason="Other currency",
                    requested_by="ARGENTAI",
                    expires_at=now + timedelta(minutes=10),
                ),
                ApprovalRecord(
                    action_type="STRATEGY_PROPOSAL_REVIEW",
                    status="PENDING",
                    requested_action={
                        "environment": "LIVE",
                        "risk_currency": "USD",
                        "risk_budget": "90",
                        "instrument": "USD/JPY",
                    },
                    request_reason="Other environment",
                    requested_by="ARGENTAI",
                    expires_at=now + timedelta(minutes=10),
                ),
                ApprovalRecord(
                    action_type="STRATEGY_PROPOSAL_REVIEW",
                    status="REJECTED",
                    requested_action={
                        "environment": "DEMO",
                        "risk_currency": "USD",
                        "risk_budget": "70",
                        "instrument": "EUR/USD",
                    },
                    request_reason="Rejected",
                    requested_by="ARGENTAI",
                    expires_at=now + timedelta(minutes=10),
                ),
            ]
        )
        session.commit()

        state, issues = build_account_risk_state(
            session,
            environment="DEMO",
            policy=_policy(),
            now=now,
        )

    engine.dispose()
    assert state.pending_proposals == 2
    assert state.open_risk_reserved == Decimal("20")
    assert state.instrument_open_positions == {"EUR/USD": 1, "GBP/USD": 1}
    assert state.instrument_risk_reserved == {"EUR/USD": Decimal("20")}
    assert state.ledger_complete is False
    assert any("ACTIVE_APPROVAL_RISK_CURRENCY_MISMATCH" in issue for issue in issues)


def test_ledger_fails_closed_for_active_approval_without_reservation_metadata():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)

    with Session(engine) as session:
        session.add(
            ApprovalRecord(
                action_type="STRATEGY_PROPOSAL_REVIEW",
                status="PENDING",
                requested_action={"environment": "DEMO", "instrument": "EUR/USD"},
                request_reason="Incomplete reservation",
                requested_by="ARGENTAI",
                expires_at=now + timedelta(minutes=10),
            )
        )
        session.commit()
        state, issues = build_account_risk_state(
            session,
            environment="DEMO",
            policy=_policy(),
            now=now,
        )

    engine.dispose()
    assert state.pending_proposals == 1
    assert state.ledger_complete is False
    assert any("ACTIVE_APPROVAL_MISSING_RISK_RESERVATION" in issue for issue in issues)
