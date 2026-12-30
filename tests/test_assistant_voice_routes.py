from fastapi.testclient import TestClient

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.main import app


def test_voice_route_rejects_unsupported_upload_before_provider_call():
    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="owner-test",
        email="owner@example.test",
    )
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/assistant/voice/transcribe",
                files={"audio": ("note.txt", b"not audio", "text/plain")},
            )
        assert response.status_code == 415
    finally:
        app.dependency_overrides.clear()



def test_voice_route_normalizes_browser_audio_mime_parameters(monkeypatch):
    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="owner-test",
        email="owner@example.test",
    )

    async def fake_transcribe_audio(*, filename, content_type, content):
        assert filename == "argentai-voice-note.webm"
        assert content_type == "audio/webm"
        assert content == b"recorded audio"
        return "Review the EUR USD market."

    monkeypatch.setattr(
        "app.assistant.voice_routes.transcribe_audio",
        fake_transcribe_audio,
    )
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/assistant/voice/transcribe",
                files={
                    "audio": (
                        "argentai-voice-note.webm",
                        b"recorded audio",
                        "audio/webm;codecs=opus",
                    )
                },
            )
        assert response.status_code == 200
        assert response.json()["transcript"] == "Review the EUR USD market."
        assert response.json()["persisted"] is False
    finally:
        app.dependency_overrides.clear()
