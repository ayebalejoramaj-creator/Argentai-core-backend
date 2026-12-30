from fastapi.testclient import TestClient

from app.auth.neon import AuthenticatedUser
from app.core.config import settings
from app.main import app


def test_auth_page_renders_only_when_neon_auth_is_configured(monkeypatch):
    monkeypatch.setattr(
        settings,
        "neon_auth_base_url",
        "https://preview-auth.example.test/neondb/auth",
    )

    with TestClient(app) as client:
        response = client.get("/auth")

    assert response.status_code == 200
    assert "Argentai" in response.text
    assert "/assets/argentai-logo.webp" in response.text
    assert "https://preview-auth.example.test/neondb/auth" in response.text
    assert "createAuthClient" in response.text
    assert '@neon/auth@0.9.0' in response.text
    assert "authResult?.error" in response.text
    assert "sessionResult?.error" in response.text
    assert "authClient.token()" in response.text
    assert "tokenResult?.data?.token" in response.text
    assert "Neon Auth did not establish a session" in response.text
    assert response.headers["cache-control"] == "no-store"


def test_auth_page_fails_closed_when_neon_auth_is_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "neon_auth_base_url", "")

    with TestClient(app) as client:
        response = client.get("/auth")

    assert response.status_code == 503


def test_current_identity_requires_a_valid_bearer_token(monkeypatch):
    monkeypatch.setattr(
        "app.auth.neon.verify_access_token",
        lambda token: AuthenticatedUser(
            id="owner-123",
            email="owner@example.test",
        ),
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer preview-token"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "id": "owner-123",
        "email": "owner@example.test",
    }


def test_current_identity_rejects_missing_bearer_token():
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_argentai_logo_asset_is_served_as_webp():
    with TestClient(app) as client:
        response = client.get("/assets/argentai-logo.webp")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/webp")
    assert response.content[:4] == b"RIFF"
    assert response.content[8:12] == b"WEBP"
