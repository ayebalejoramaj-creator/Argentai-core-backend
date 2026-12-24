from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.approvals.models import ApprovalRecord
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.base import Base
from app.db.session import get_db
from app.journal.models import TradeDecision
from app.main import app


def _client_and_engine():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="owner-test",
        email="owner@example.test",
    )
    return TestClient(app), engine


def _cleanup(client, engine):
    client.close()
    engine.dispose()
    app.dependency_overrides.clear()


def test_journal_records_no_trade_decisions():
    client, engine = _client_and_engine()
    try:
        created = client.post(
            "/api/v1/journal/decisions",
            json={
                "instrument": "EUR/USD",
                "market": "FOREX",
                "timeframe": "1h",
                "strategy_name": "intraday",
                "strategy_version": "1.0",
                "decision": "NO_TRADE",
                "rationale": "Evidence did not meet the strategy threshold.",
                "confidence_score": "0.42",
                "analysis_context": {"data_quality": "verified"},
            },
        )

        assert created.status_code == 201
        decision = created.json()["decision"]
        assert decision["decision"] == "NO_TRADE"
        assert decision["instrument"] == "EUR/USD"

        listed = client.get(
            "/api/v1/journal/decisions",
            params={"decision": "NO_TRADE"},
        )
        assert listed.status_code == 200
        assert listed.json()["count"] == 1
        assert listed.json()["decisions"][0]["id"] == decision["id"]
    finally:
        _cleanup(client, engine)


def test_journal_trade_record_and_events_do_not_execute_orders():
    client, engine = _client_and_engine()
    try:
        decision_response = client.post(
            "/api/v1/journal/decisions",
            json={
                "instrument": "EUR/USD",
                "market": "FOREX",
                "timeframe": "1h",
                "strategy_name": "intraday",
                "strategy_version": "1.0",
                "decision": "BUY",
                "rationale": "A hypothetical approved journal entry.",
            },
        )
        assert decision_response.status_code == 201
        decision_id = decision_response.json()["decision"]["id"]

        trade_response = client.post(
            "/api/v1/journal/trades",
            json={
                "decision_id": decision_id,
                "instrument": "EUR/USD",
                "market": "FOREX",
                "timeframe": "1h",
                "strategy_name": "intraday",
                "strategy_version": "1.0",
                "environment": "DEMO",
                "side": "LONG",
                "status": "CLOSED",
                "entry_price": "1.08000",
                "exit_price": "1.08400",
                "stop_loss": "1.07700",
                "take_profit": "1.08600",
                "position_size": "1000",
                "planned_risk_amount": "3",
                "risk_currency": "usd",
                "realized_pnl": "4",
                "pnl_currency": "USD",
                "result_r": "1.333333",
                "approval_status": "APPROVED",
                "opened_at": "2027-01-02T09:00:00Z",
                "closed_at": "2027-01-02T12:00:00Z",
            },
        )
        assert trade_response.status_code == 201
        trade = trade_response.json()["trade"]
        assert trade["environment"] == "DEMO"
        assert trade["status"] == "CLOSED"
        assert trade["journal_only"] is True
        assert trade["broker_order_submitted"] is False
        trade_id = trade["id"]

        event_response = client.post(
            f"/api/v1/journal/trades/{trade_id}/events",
            json={
                "event_type": "REVIEW",
                "description": "Trade followed the recorded plan.",
                "event_data": {"discipline": "FOLLOWED"},
            },
        )
        assert event_response.status_code == 201
        assert event_response.json()["event"]["event_type"] == "REVIEW"

        events = client.get(f"/api/v1/journal/trades/{trade_id}/events")
        assert events.status_code == 200
        assert events.json()["count"] == 2
    finally:
        _cleanup(client, engine)



def test_journal_requires_currency_for_planned_risk():
    client, engine = _client_and_engine()
    try:
        response = client.post(
            "/api/v1/journal/trades",
            json={
                "instrument": "EUR/USD",
                "market": "FOREX",
                "timeframe": "1h",
                "strategy_name": "intraday",
                "strategy_version": "1.0",
                "environment": "DEMO",
                "side": "LONG",
                "status": "OPEN",
                "entry_price": "1.08000",
                "stop_loss": "1.07700",
                "position_size": "1000",
                "planned_risk_amount": "3",
                "opened_at": "2027-01-02T09:00:00Z",
            },
        )
        assert response.status_code == 422
        assert "risk_currency" in response.text
    finally:
        _cleanup(client, engine)


def test_journal_normalizes_planned_risk_currency():
    client, engine = _client_and_engine()
    try:
        response = client.post(
            "/api/v1/journal/trades",
            json={
                "instrument": "EUR/USD",
                "market": "FOREX",
                "timeframe": "1h",
                "strategy_name": "intraday",
                "strategy_version": "1.0",
                "environment": "DEMO",
                "side": "LONG",
                "status": "OPEN",
                "entry_price": "1.08000",
                "stop_loss": "1.07700",
                "position_size": "1000",
                "planned_risk_amount": "3",
                "risk_currency": "usd",
                "opened_at": "2027-01-02T09:00:00Z",
            },
        )
        assert response.status_code == 201
        assert response.json()["trade"]["risk_currency"] == "USD"
    finally:
        _cleanup(client, engine)

def test_journal_rejects_closed_trade_without_exit_details():
    client, engine = _client_and_engine()
    try:
        response = client.post(
            "/api/v1/journal/trades",
            json={
                "instrument": "EUR/USD",
                "market": "FOREX",
                "timeframe": "1h",
                "strategy_name": "intraday",
                "strategy_version": "1.0",
                "environment": "DEMO",
                "side": "LONG",
                "status": "CLOSED",
                "opened_at": "2027-01-02T09:00:00Z",
            },
        )
        assert response.status_code == 422
    finally:
        _cleanup(client, engine)



def test_journal_rejects_non_ascii_pnl_currency_code():
    client, engine = _client_and_engine()
    try:
        response = client.post(
            "/api/v1/journal/trades",
            json={
                "instrument": "EUR/USD",
                "market": "FOREX",
                "timeframe": "1h",
                "strategy_name": "intraday",
                "strategy_version": "1.0",
                "environment": "DEMO",
                "side": "LONG",
                "status": "CLOSED",
                "entry_price": "1.08000",
                "exit_price": "1.08400",
                "realized_pnl": "4",
                "pnl_currency": "US£",
                "opened_at": "2027-01-02T09:00:00Z",
                "closed_at": "2027-01-02T12:00:00Z",
            },
        )
        assert response.status_code == 422
    finally:
        _cleanup(client, engine)


def test_journal_endpoints_require_owner_authentication():
    client, engine = _client_and_engine()
    try:
        app.dependency_overrides.pop(require_argentai_owner)
        response = client.get("/api/v1/journal/trades")
        assert response.status_code == 401
    finally:
        _cleanup(client, engine)


def test_journal_requires_currency_for_realized_pnl():
    client, engine = _client_and_engine()
    try:
        response = client.post(
            "/api/v1/journal/trades",
            json={
                "instrument": "EUR/USD",
                "market": "FOREX",
                "timeframe": "1h",
                "strategy_name": "intraday",
                "strategy_version": "1.0",
                "environment": "DEMO",
                "side": "LONG",
                "status": "CLOSED",
                "entry_price": "1.08000",
                "exit_price": "1.08400",
                "realized_pnl": "4",
                "opened_at": "2027-01-02T09:00:00Z",
                "closed_at": "2027-01-02T12:00:00Z",
            },
        )
        assert response.status_code == 422
        assert "pnl_currency" in response.text
    finally:
        _cleanup(client, engine)

def test_journal_performance_endpoint_separates_currency_and_environment():
    client, engine = _client_and_engine()
    try:
        base_trade = {
            "instrument": "EUR/USD",
            "market": "FOREX",
            "timeframe": "1h",
            "strategy_name": "intraday",
            "strategy_version": "1.0",
            "side": "LONG",
            "status": "CLOSED",
            "entry_price": "1.08000",
            "exit_price": "1.08400",
            "opened_at": "2027-01-02T09:00:00Z",
            "closed_at": "2027-01-02T12:00:00Z",
        }
        records = [
            {**base_trade, "environment": "DEMO", "realized_pnl": "10",
             "pnl_currency": "USD"},
            {**base_trade, "environment": "DEMO", "realized_pnl": "-4",
             "pnl_currency": "USD"},
            {**base_trade, "environment": "DEMO", "realized_pnl": "20",
             "pnl_currency": "UGX"},
            {**base_trade, "environment": "LIVE", "realized_pnl": "100",
             "pnl_currency": "USD"},
            {**base_trade, "environment": "DEMO"},
        ]

        for record in records:
            response = client.post("/api/v1/journal/trades", json=record)
            assert response.status_code == 201

        response = client.get("/api/v1/journal/performance")
        assert response.status_code == 200
        result = response.json()
        summaries = {
            (item["environment"], item["currency"]): item
            for item in result["summaries"]
        }

        assert Decimal(summaries[("DEMO", "USD")]["net_realized_pnl"]) == Decimal("6")
        assert summaries[("DEMO", "USD")]["closed_trades"] == 2
        assert Decimal(summaries[("DEMO", "UGX")]["net_realized_pnl"]) == Decimal("20")
        assert Decimal(summaries[("LIVE", "USD")]["net_realized_pnl"]) == Decimal("100")
        assert result["currency_conversion"] == "NOT_PERFORMED"
        assert result["data_quality"][0]["excluded_missing_both"] == 1

        filtered = client.get(
            "/api/v1/journal/performance",
            params={"environment": "DEMO", "currency": "usd"},
        )
        assert filtered.status_code == 200
        assert filtered.json()["count"] == 1
        assert filtered.json()["summaries"][0]["currency"] == "USD"
        assert filtered.json()["data_quality"][0]["closed_trades"] == 4
    finally:
        _cleanup(client, engine)



def test_approved_reservation_is_consumed_once_by_matching_journal_trade():
    client, engine = _client_and_engine()
    try:
        with Session(engine) as session:
            decision = TradeDecision(
                instrument="EUR/USD",
                market="FOREX",
                timeframe="1h",
                strategy_name="Trend Pullback",
                strategy_version="1.0",
                decision="BUY",
                rationale="Approved proposal",
                proposed_entry=Decimal("1.1000"),
                proposed_stop_loss=Decimal("1.0950"),
                proposed_take_profit=Decimal("1.1100"),
            )
            session.add(decision)
            session.flush()
            approval = ApprovalRecord(
                decision_id=decision.id,
                action_type="STRATEGY_PROPOSAL_REVIEW",
                status="APPROVED",
                requested_action={
                    "action": "REVIEW_PROPOSAL_ONLY",
                    "instrument": "EUR/USD",
                    "decision": "BUY",
                    "environment": "DEMO",
                    "risk_currency": "UGX",
                    "risk_budget": "1250",
                    "position_size_units": "50",
                    "execution_enabled": False,
                },
                request_reason="Approved proposal",
                requested_by="ARGENTAI",
                reviewed_by="OWNER",
                expires_at=datetime.now(UTC) + timedelta(minutes=10),
                reviewed_at=datetime.now(UTC),
            )
            session.add(approval)
            session.commit()
            approval_id = str(approval.id)
            decision_id = str(decision.id)

        payload = {
            "approval_id": approval_id,
            "decision_id": decision_id,
            "instrument": "EUR/USD",
            "market": "FOREX",
            "timeframe": "1h",
            "strategy_name": "Trend Pullback",
            "strategy_version": "1.0",
            "environment": "DEMO",
            "side": "LONG",
            "status": "OPEN",
            "entry_price": "1.1000",
            "stop_loss": "1.0950",
            "take_profit": "1.1100",
            "position_size": "50",
            "planned_risk_amount": "1250",
            "risk_currency": "UGX",
            "approval_status": "APPROVED",
            "opened_at": "2026-12-24T09:00:00Z",
        }
        created = client.post("/api/v1/journal/trades", json=payload)
        assert created.status_code == 201
        trade_id = created.json()["trade"]["id"]

        with Session(engine) as session:
            stored = session.get(ApprovalRecord, UUID(approval_id))
            assert str(stored.trade_id) == trade_id

        duplicate = client.post("/api/v1/journal/trades", json=payload)
        assert duplicate.status_code == 409
    finally:
        _cleanup(client, engine)
