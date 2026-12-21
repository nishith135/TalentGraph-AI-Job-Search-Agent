"""Issue a signed local JWT after verifying an app_users password."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from getpass import getpass
import os
import sys
from typing import Any

import jwt

from scripts.local_auth import connect, validate_email, verify_password


def issue_token(email: str, password: str, *, database_url: str | None = None, ttl_seconds: int = 3600) -> str:
    """Verify a local user and issue a bounded, signed access token."""
    normalized_email = validate_email(email)
    if not 60 <= ttl_seconds <= 86_400:
        raise ValueError("ttl_seconds must be between 60 and 86400")
    secret = os.getenv("JWT_SECRET")
    if not secret or len(secret) < 32:
        raise RuntimeError("JWT_SECRET must be set to at least 32 characters")
    algorithm = os.getenv("JWT_ALGORITHM", "HS256")
    if algorithm not in {"HS256", "HS384", "HS512"}:
        raise RuntimeError("JWT_ALGORITHM must be HS256, HS384, or HS512")

    connection = connect(database_url)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, email, display_name, password_hash FROM app_users WHERE lower(email) = lower(%s)",
                (normalized_email,),
            )
            row = cursor.fetchone()
        if row is None or not verify_password(password, row[3]):
            raise ValueError("invalid email or password")
        now = datetime.now(timezone.utc)
        claims: dict[str, Any] = {
            "sub": str(row[0]),
            "email": str(row[1]),
            "display_name": str(row[2]),
            "iat": now,
            "exp": now + timedelta(seconds=ttl_seconds),
        }
        issuer = os.getenv("JWT_ISSUER")
        audience = os.getenv("JWT_AUDIENCE")
        if issuer:
            claims["iss"] = issuer
        if audience:
            claims["aud"] = audience
        return str(jwt.encode(claims, secret, algorithm=algorithm))
    finally:
        connection.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password")
    parser.add_argument("--ttl-seconds", type=int, default=3600)
    parser.add_argument("--database-url")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    password = args.password or getpass("Password: ")
    try:
        token = issue_token(args.email, password, database_url=args.database_url, ttl_seconds=args.ttl_seconds)
    except (RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    except Exception:
        print("Error: local token could not be issued.", file=sys.stderr)
        return 1
    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
