from fastapi.testclient import TestClient

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.core.config import settings
from app.main import app


def test_assistant_status_reports_readiness_without_exposing_secrets(monkeypatch):
    monkeypatch.setattr(settings, "assistant_api_key", "")
    monkeypatch.setattr(settings, "assistant_model", "")
    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="owner-test",
        email="owner@example.test",
    )
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/assistant/status")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ready"
        assert payload["chat"]["local_ready"] is True
        assert payload["chat"]["provider_independent"] is True
        assert payload["chat"]["external_provider_configured"] is False
        assert payload["chat"]["configured"] is True
        assert payload["multimodal"]["image_input"]["supported"] is False
        assert payload["multimodal"]["voice_output"]["supported"] is False
        assert payload["voice_transcription"]["audio_persisted"] is False
        assert payload["conversation_memory"]["owner_scoped"] is True
        assert payload["trading"]["execution_enabled"] is False
        assert "test-key" not in response.text
    finally:
        app.dependency_overrides.clear()
