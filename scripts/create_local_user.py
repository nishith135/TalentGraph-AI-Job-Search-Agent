"""Create a local TalentGraph user with a scrypt password hash."""

from __future__ import annotations

import argparse
from getpass import getpass
import sys
from uuid import UUID

from scripts.local_auth import connect, hash_password, validate_display_name, validate_email


def create_user(email: str, display_name: str, password: str, *, database_url: str | None = None) -> str:
    """Create one app user and return its UUID."""
    normalized_email = validate_email(email)
    normalized_name = validate_display_name(display_name)
    password_hash = hash_password(password)
    connection = connect(database_url)
    try:
        with connection.cursor() as cursor:
            cursor.execute("ALTER TABLE app_users ADD COLUMN IF NOT EXISTS password_hash text")
            cursor.execute(
                """INSERT INTO app_users (email, display_name, password_hash)
                   VALUES (%s, %s, %s)
                   RETURNING id""",
                (normalized_email, normalized_name, password_hash),
            )
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("user was not created")
            user_id = str(UUID(str(row[0])))
        connection.commit()
        return user_id
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--password")
    parser.add_argument("--database-url")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    password = args.password or getpass("Password (12+ characters): ")
    try:
        user_id = create_user(args.email, args.display_name, password, database_url=args.database_url)
    except (RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    except Exception:
        print("Error: local user could not be created.", file=sys.stderr)
        return 1
    print(f"Created local user {user_id} ({args.email.strip().lower()}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
