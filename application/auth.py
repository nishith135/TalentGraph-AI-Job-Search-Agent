"""Verified Supabase Auth principals for user-scoped application routes."""

import os
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, create_client


class AuthenticationError(ValueError):
    """Raised when a bearer token cannot be verified."""


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str
    access_token: str


class TokenVerifier(Protocol):
    def verify(self, access_token: str) -> AuthenticatedUser: ...


class SupabaseTokenVerifier:
    """Verify access tokens through Supabase Auth, never from client claims."""

    def __init__(self, client_factory: Callable[[str, str], Client] = create_client) -> None:
        self._client_factory = client_factory

    def verify(self, access_token: str) -> AuthenticatedUser:
        load_dotenv()
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_KEY")
        if not url or not key:
            raise AuthenticationError("authentication is not configured")
        try:
            response: Any = self._client_factory(url, key).auth.get_user(access_token)
            user = getattr(response, "user", None)
            user_id = getattr(user, "id", None)
            if not isinstance(user_id, str) or not user_id.strip():
                raise AuthenticationError("token has no user")
        except AuthenticationError:
            raise
        except Exception as error:
            raise AuthenticationError("token verification failed") from error
        return AuthenticatedUser(user_id=user_id, access_token=access_token)


auth_verifier: TokenVerifier = SupabaseTokenVerifier()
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
