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
