from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def test_system_status_reports_implemented_phase_five_components():
    with TestClient(app) as client:
        response = client.get("/api/v1/status")

    assert response.status_code == 200

    payload = response.json()

    assert payload["systems"]["strategies"] == "implemented_initial_read_only"
    assert payload["systems"]["risk_management"] == "implemented_initial"
    assert payload["systems"]["approvals"] == "implemented_preview"
    assert payload["systems"]["monitoring"] == "diagnostics_available"


def test_system_status_keeps_unimplemented_components_planned():
    with TestClient(app) as client:
        response = client.get("/api/v1/status")

    systems = response.json()["systems"]

    assert systems["memory"] == "assistant_conversations_requires_migration"
    assert systems["trading_journal"] == "implemented_initial"


def test_system_status_does_not_imply_live_trading_is_enabled():
    with TestClient(app) as client:
        response = client.get("/api/v1/status")

    payload = response.json()

    assert payload["mode"] == settings.trading_mode
    assert settings.trading_mode == "DEMO_FIRST"
    assert payload["live_trading_enabled"] is False
    assert payload["trading_authority"] == "HUMAN_APPROVAL_REQUIRED"
