
from fastapi.testclient import TestClient

from app.diagnostics.connectivity import build_connectivity_snapshot
from app.main import app


def test_connectivity_endpoint_rejects_missing_key(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_DIAGNOSTIC_TOKEN", "test-secret")

    with TestClient(app) as client:
        response = client.get("/api/v1/diagnostics/connectivity")

    assert response.status_code == 401


def test_connectivity_endpoint_rejects_invalid_key(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_DIAGNOSTIC_TOKEN", "test-secret")

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/diagnostics/connectivity",
            headers={"X-Argentai-Diagnostic-Key": "wrong-secret"},
        )

    assert response.status_code == 401


def test_connectivity_endpoint_rejects_requests_when_key_is_not_configured(
    monkeypatch,
):
    monkeypatch.delenv("MARKET_DATA_DIAGNOSTIC_TOKEN", raising=False)

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/diagnostics/connectivity",
            headers={"X-Argentai-Diagnostic-Key": "some-secret"},
        )

    assert response.status_code == 503


def test_connectivity_endpoint_returns_snapshot_for_authorized_request(
    monkeypatch,
):
    monkeypatch.setenv("MARKET_DATA_DIAGNOSTIC_TOKEN", "test-secret")

    monkeypatch.setattr(
        "app.main.run_runtime_checks",
        lambda application: build_connectivity_snapshot(),
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/diagnostics/connectivity",
            headers={"X-Argentai-Diagnostic-Key": "test-secret"},
        )

    assert response.status_code == 200

    payload = response.json()

    assert payload["schema_version"] == "1.0"
    assert payload["overall_status"] == "not_verified"
    assert isinstance(payload["nodes"], list)
    assert isinstance(payload["connections"], list)
    assert len(payload["nodes"]) > 0
    assert len(payload["connections"]) > 0
