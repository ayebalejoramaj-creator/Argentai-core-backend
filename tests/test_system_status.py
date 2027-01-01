from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

import app.main as main_module
from app.core.config import settings


class FakeSession:
    def __init__(self, error=None):
        self.error = error
        self.queries = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, statement):
        self.queries += 1
        if self.error is not None:
            raise self.error
        return None


def install_memory_session(monkeypatch, session):
    monkeypatch.setattr(
        main_module,
        "get_session_factory",
        lambda: lambda: session,
    )


def test_system_status_reports_implemented_phase_five_components(monkeypatch):
    install_memory_session(monkeypatch, FakeSession())

    with TestClient(main_module.app) as client:
        response = client.get("/api/v1/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["systems"]["memory"] == "schema_available"
    assert payload["systems"]["strategies"] == "implemented_initial_read_only"
    assert payload["systems"]["risk_management"] == "implemented_initial"
    assert payload["systems"]["approvals"] == "implemented_preview"
    assert payload["systems"]["monitoring"] == "diagnostics_available"
    assert payload["systems"]["broker_risk_sizing_inputs"] == (
        "awaiting_verified_instrument_specifications"
    )
    assert payload["systems"]["live_currency_reference_rates"] in {
        "credentials_configured_connectivity_unverified",
        "not_configured",
    }


def test_system_status_reports_memory_unavailable_when_table_check_fails(monkeypatch):
    install_memory_session(
        monkeypatch,
        FakeSession(SQLAlchemyError("table check failed")),
    )

    with TestClient(main_module.app) as client:
        response = client.get("/api/v1/status")

    assert response.status_code == 200
    assert response.json()["systems"]["memory"] == "unavailable"


def test_system_status_does_not_imply_live_trading_is_enabled(monkeypatch):
    install_memory_session(monkeypatch, FakeSession())

    with TestClient(main_module.app) as client:
        response = client.get("/api/v1/status")

    payload = response.json()
    assert payload["mode"] == settings.trading_mode
    assert settings.trading_mode == "DEMO_FIRST"
    assert payload["live_trading_enabled"] is False
    assert payload["trading_authority"] == "HUMAN_APPROVAL_REQUIRED"
