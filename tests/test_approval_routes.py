from datetime import UTC, datetime, timedelta

import app.db.models  # noqa: F401
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.approvals.models import ApprovalRecord
from app.auth.neon import AuthenticatedUser
from app.db.base import Base
from app.db.session import get_db
from app.journal.models import Trade
from app.main import app


def _session_override(session):
    def dependency():
        yield session

    return dependency


def _test_engine():
    return create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )


def test_pending_approvals_requires_authenticated_owner(monkeypatch):
    engine = _test_engine()
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        app.dependency_overrides[get_db] = _session_override(session)
        monkeypatch.setattr(
            "app.auth.neon.verify_access_token",
            lambda token: AuthenticatedUser(id="not-the-owner"),
        )
        monkeypatch.setattr(
            "app.auth.neon.settings.argentai_owner_user_id",
            "owner-123",
        )

        try:
            with TestClient(app) as client:
                response = client.get(
                    "/api/v1/approvals/pending",
                    headers={"Authorization": "Bearer valid-token"},
                )
        finally:
            app.dependency_overrides.clear()

    engine.dispose()
    assert response.status_code == 403


def test_owner_can_review_proposal_without_creating_trade(monkeypatch):
    engine = _test_engine()
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        approval = ApprovalRecord(
            action_type="STRATEGY_PROPOSAL_REVIEW",
            status="PENDING",
            requested_action={"execution_enabled": False},
            request_reason="Test proposal",
            requested_by="ARGENTAI",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        session.add(approval)
        session.commit()
        approval_id = approval.id

        app.dependency_overrides[get_db] = _session_override(session)
        monkeypatch.setattr(
            "app.auth.neon.verify_access_token",
            lambda token: AuthenticatedUser(id="owner-123"),
        )
        monkeypatch.setattr(
            "app.auth.neon.settings.argentai_owner_user_id",
            "owner-123",
        )

        try:
            with TestClient(app) as client:
                response = client.post(
                    f"/api/v1/approvals/{approval_id}/review",
                    headers={"Authorization": "Bearer valid-token"},
                    json={
                        "approve": True,
                        "review_reason": "Reviewed by the account owner.",
                    },
                )
        finally:
            app.dependency_overrides.clear()

        assert response.status_code == 200
        payload = response.json()
        assert payload["approval"]["status"] == "APPROVED"
        assert payload["approval"]["reviewed_by"] == "owner-123"
        assert payload["trade_created"] is False
        assert payload["order_submitted"] is False
        assert payload["execution_enabled"] is False
        assert session.scalar(select(func.count()).select_from(Trade)) == 0

    engine.dispose()
