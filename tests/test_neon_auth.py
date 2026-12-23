from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException

from app.auth import neon


def _make_token(private_key, *, issuer="https://auth.example.test", subject="owner-123"):
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": subject,
            "email": "owner@example.test",
            "iat": now,
            "exp": now + timedelta(minutes=10),
            "iss": issuer,
            "aud": issuer,
        },
        private_key,
        algorithm="EdDSA",
        headers={"kid": "test-key"},
    )


def test_verify_access_token_checks_signature_and_returns_subject(monkeypatch):
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()
    monkeypatch.setattr(\n        neon.settings,\n        "neon_auth_base_url",\n        "https://auth.example.test/neondb/auth",\n    )
    monkeypatch.setattr(\n        neon.settings,\n        "neon_auth_jwks_url",\n        "https://auth.example.test/neondb/auth/.well-known/jwks.json",\n    )
    monkeypatch.setattr(
        neon,
        "_jwks_client",
        lambda url: SimpleNamespace(
            get_signing_key_from_jwt=lambda token: SimpleNamespace(key=public_key)
        ),
    )

    user = neon.verify_access_token(_make_token(private_key))

    assert user.id == "owner-123"
    assert user.email == "owner@example.test"


def test_verify_access_token_rejects_wrong_issuer(monkeypatch):
    private_key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(\n        neon.settings,\n        "neon_auth_base_url",\n        "https://auth.example.test/neondb/auth",\n    )
    monkeypatch.setattr(\n        neon.settings,\n        "neon_auth_jwks_url",\n        "https://auth.example.test/neondb/auth/.well-known/jwks.json",\n    )
    monkeypatch.setattr(
        neon,
        "_jwks_client",
        lambda url: SimpleNamespace(
            get_signing_key_from_jwt=lambda token: SimpleNamespace(
                key=private_key.public_key()
            )
        ),
    )

    with pytest.raises(HTTPException) as error:
        neon.verify_access_token(
            _make_token(private_key, issuer="https://attacker.example.test")
        )

    assert error.value.status_code == 401


def test_current_user_rejects_missing_bearer_token():
    with pytest.raises(HTTPException) as error:
        neon.get_current_user(credentials=None)

    assert error.value.status_code == 401


def test_owner_guard_rejects_another_authenticated_user(monkeypatch):
    monkeypatch.setattr(neon.settings, "argentai_owner_user_id", "owner-123")

    with pytest.raises(HTTPException) as error:
        neon.require_argentai_owner(user=neon.AuthenticatedUser(id="other-user"))

    assert error.value.status_code == 403


def test_owner_guard_fails_closed_until_owner_is_configured(monkeypatch):
    monkeypatch.setattr(neon.settings, "argentai_owner_user_id", "")

    with pytest.raises(HTTPException) as error:
        neon.require_argentai_owner(user=neon.AuthenticatedUser(id="owner-123"))

    assert error.value.status_code == 503
