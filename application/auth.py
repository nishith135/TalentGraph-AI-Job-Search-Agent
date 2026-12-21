"""Local JWT authentication for user-scoped application routes."""

from dataclasses import dataclass
import os
from typing import Any, Callable, Protocol
from uuid import UUID

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


class AuthenticationError(ValueError):
    """Raised when a bearer token cannot be verified."""


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str
    access_token: str
    email: str | None = None
    display_name: str | None = None


class TokenVerifier(Protocol):
    def verify(self, access_token: str) -> AuthenticatedUser: ...


def _valid_user_id(value: Any) -> str:
    if not isinstance(value, str):
        raise AuthenticationError("token has no user")
    try:
        return str(UUID(value))
    except ValueError:
        raise AuthenticationError("token user is invalid") from None


class LocalJWTTokenVerifier:
    """Verify a locally issued JWT without trusting client-supplied identity fields."""

    def __init__(self, decoder: Callable[..., dict[str, Any]] = jwt.decode) -> None:
        self._decoder = decoder

    def verify(self, access_token: str) -> AuthenticatedUser:
        load_dotenv()
        secret = os.getenv("JWT_SECRET")
        if not secret:
            raise AuthenticationError("authentication is not configured")
        algorithm = os.getenv("JWT_ALGORITHM", "HS256")
        if algorithm not in {"HS256", "HS384", "HS512"}:
            raise AuthenticationError("unsupported token algorithm")
        decode_kwargs: dict[str, Any] = {
            "algorithms": [algorithm],
            "options": {"require": ["sub", "exp"]},
        }
        issuer = os.getenv("JWT_ISSUER")
        audience = os.getenv("JWT_AUDIENCE")
        if issuer:
            decode_kwargs["issuer"] = issuer
        if audience:
            decode_kwargs["audience"] = audience
        try:
            claims = self._decoder(access_token, secret, **decode_kwargs)
            user_id = _valid_user_id(claims.get("sub"))
            email = claims.get("email")
            if email is not None and (not isinstance(email, str) or len(email) > 320):
                raise AuthenticationError("token email is invalid")
            display_name = claims.get("display_name")
            if display_name is not None and (not isinstance(display_name, str) or len(display_name) > 200):
                raise AuthenticationError("token display name is invalid")
        except AuthenticationError:
            raise
        except Exception as error:
            raise AuthenticationError("token verification failed") from error
        return AuthenticatedUser(user_id=user_id, access_token=access_token, email=email, display_name=display_name)


auth_verifier: TokenVerifier = LocalJWTTokenVerifier()
_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthenticatedUser:
    """Return a verified principal or one stable, non-sensitive 401 response."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Authentication is required."},
        )
    try:
        return auth_verifier.verify(credentials.credentials)
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Authentication is required."},
        ) from None
