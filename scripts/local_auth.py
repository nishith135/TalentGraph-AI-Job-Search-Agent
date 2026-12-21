"""Shared local-user password and database helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from typing import Any

EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PASSWORD_SCHEME = "scrypt"
SCRYPT_N = 16_384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32


def validate_email(email: str) -> str:
    """Return a normalized email or raise a user-safe validation error."""
    normalized = email.strip().lower()
    if len(normalized) > 320 or not EMAIL_PATTERN.fullmatch(normalized):
        raise ValueError("email must be a valid address")
    return normalized


def validate_display_name(display_name: str) -> str:
    """Validate the display name accepted by the local schema."""
    value = display_name.strip()
    if not 1 <= len(value) <= 200 or any(ord(char) < 32 for char in value):
        raise ValueError("display name must be 1-200 characters without control characters")
    return value


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Hash a password using salted, memory-hard scrypt."""
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("password must be between 12 and 1024 characters")
    actual_salt = salt or os.urandom(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=actual_salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return "{}${}${}${}".format(
        PASSWORD_SCHEME,
        SCRYPT_N,
        base64.urlsafe_b64encode(actual_salt).decode("ascii").rstrip("="),
        base64.urlsafe_b64encode(derived).decode("ascii").rstrip("="),
    )


def verify_password(password: str, encoded: str) -> bool:
    """Verify only hashes produced by :func:`hash_password`."""
    try:
        scheme, n_text, salt_text, digest_text = encoded.split("$", 3)
        if scheme != PASSWORD_SCHEME or int(n_text) != SCRYPT_N:
            return False
        salt = base64.urlsafe_b64decode(salt_text + "===")
        expected = base64.urlsafe_b64decode(digest_text + "===")
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=SCRYPT_N,
            r=SCRYPT_R,
            p=SCRYPT_P,
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except (TypeError, ValueError, UnicodeError):
        return False


def database_url(value: str | None = None) -> str:
    """Read a PostgreSQL URL without printing or exposing it."""
    result = value or os.getenv("DATABASE_URL")
    if not result or not result.startswith(("postgresql://", "postgres://")):
        raise RuntimeError("DATABASE_URL must be a PostgreSQL connection URL")
    return result


def connect(value: str | None = None) -> Any:
    """Open a PostgreSQL connection using the installed psycopg driver."""
    try:
        import psycopg
    except ImportError as error:
        raise RuntimeError("psycopg is required for local user tooling") from error
    return psycopg.connect(database_url(value))
