"""Neon Managed Better Auth JWT verification and owner authorization."""

from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlsplit

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError
from jwt.exceptions import PyJWTError

from app.core.config import settings

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str | None = None


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


def _auth_issuer() -> str:
    base_url = settings.neon_auth_base_url.strip()
    parsed = urlsplit(base_url)

    if parsed.scheme != "https" or not parsed.netloc or parsed.query or parsed.fragment:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neon Auth is not configured with a valid HTTPS URL.",
        )

    return f"{parsed.scheme}://{parsed.netloc}"


def verify_access_token(token: str) -> AuthenticatedUser:
    """Verify a Neon Auth EdDSA JWT against the branch-specific JWKS."""
    base_url = settings.neon_auth_base_url.strip()
    jwks_url = settings.neon_auth_jwks_url.strip()

    if not base_url or not jwks_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neon Auth token verification is not configured.",
        )

    issuer = _auth_issuer()
    parsed_jwks = urlsplit(jwks_url)
    if parsed_jwks.scheme != "https" or not parsed_jwks.netloc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neon Auth JWKS URL must use HTTPS.",
        )

    try:
        signing_key = _jwks_client(jwks_url).get_signing_key_from_jwt(token)
    except PyJWKClientConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Neon Auth signing keys are temporarily unavailable.",
        ) from exc
    except PyJWKClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The supplied access token is invalid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    try:
        claims = jwt.decode(
            token,
            key=signing_key.key,
            algorithms=["EdDSA"],
            issuer=issuer,
            audience=[issuer, base_url.rstrip("/")],
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The supplied access token is invalid or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_id = claims.get("sub")
    if not isinstance(user_id, str) or not user_id.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The access token does not identify a user.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    email = claims.get("email")
    return AuthenticatedUser(
        id=user_id,
        email=email if isinstance(email, str) else None,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    """Return the user represented by a verified Bearer token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A Neon Auth Bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return verify_access_token(credentials.credentials)


def require_argentai_owner(
    user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """Restrict sensitive approval actions to the configured owner user ID."""
    owner_user_id = settings.argentai_owner_user_id.strip()
    if not owner_user_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The Argentai owner account has not been configured.",
        )

    if user.id != owner_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the configured Argentai owner can review proposals.",
        )

    return user
