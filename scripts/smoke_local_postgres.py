"""Non-destructive smoke checks for the local PostgreSQL persistence schema.

The checks run in one transaction and always roll it back.  They are intentionally
limited to local hosts so a production or shared database cannot be modified by
accident.  Run with ``python scripts/smoke_local_postgres.py``.
"""

from __future__ import annotations

import os
import sys
from contextlib import closing
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
REQUIRED_TABLES = {
    "job_postings",
    "app_users",
    "candidate_profiles",
    "applications",
    "application_events",
}
REQUIRED_FUNCTIONS = {
    "prepare_application",
    "approve_application",
    "cancel_application",
    "send_application_dry_run",
}


class SmokeCheckError(RuntimeError):
    """A local database smoke check failed."""


@dataclass(frozen=True)
class SmokeResult:
    """Human-readable smoke-test summary."""

    application_id: str
    event_count: int
    second_user_application_id: str


def _database_url() -> str | None:
    value = os.getenv("DATABASE_URL", "").strip()
    return value or None


def _require_local_url(database_url: str) -> None:
    parsed = urlparse(database_url)
    host = (parsed.hostname or "").lower()
    if host not in LOCAL_HOSTS:
        raise SmokeCheckError(
            "Refusing to run: DATABASE_URL must point to localhost, 127.0.0.1, or ::1."
        )


def _fetch_value(cursor: Any, query: str, parameters: tuple[Any, ...] = ()) -> Any:
    cursor.execute(query, parameters)
    row = cursor.fetchone()
    if row is None:
        raise SmokeCheckError("The database returned no result for a required check.")
    return row[0]


def _assert_schema(cursor: Any) -> None:
    vector_available = _fetch_value(
        cursor,
        "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')",
    )
    if not vector_available:
        raise SmokeCheckError("pgvector is not installed in the connected database.")

    cursor.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = ANY(%s)",
        (list(REQUIRED_TABLES),),
    )
    tables = {row[0] for row in cursor.fetchall()}
    missing_tables = REQUIRED_TABLES - tables
    if missing_tables:
        raise SmokeCheckError(f"Missing required tables: {', '.join(sorted(missing_tables))}")

    cursor.execute(
        "SELECT routine_name FROM information_schema.routines "
        "WHERE routine_schema = 'public' AND routine_name = ANY(%s)",
        (list(REQUIRED_FUNCTIONS),),
    )
    functions = {row[0] for row in cursor.fetchall()}
    missing_functions = REQUIRED_FUNCTIONS - functions
    if missing_functions:
        raise SmokeCheckError(
            f"Missing required lifecycle functions: {', '.join(sorted(missing_functions))}"
        )


def _set_user(cursor: Any, user_id: str) -> None:
    cursor.execute("SELECT set_config('app.current_user_id', %s, true)", (user_id,))


def _prepare(cursor: Any, user_id: str, idempotency_key: str) -> str:
    fingerprint = _fingerprint(idempotency_key)
    cursor.execute(
        """
        INSERT INTO public.app_users (id, email, display_name)
        VALUES (%s::uuid, %s, %s)
        ON CONFLICT (id) DO NOTHING
        """,
        (user_id, f"{idempotency_key}@example.invalid", f"Smoke {idempotency_key}"),
    )
    cursor.execute(
        """
        SELECT (public.prepare_application(
            %s, 'smoke', 'https://example.invalid/jobs/' || %s,
            'Smoke Engineer', 'TalentGraph Smoke Test', 'jobs@example.invalid',
            'Smoke Recruiter', 'apply_email', 'Application for Smoke Engineer',
            'This is a transactional local smoke-test message.',
            'managed://smoke/' || %s || '.pdf',
            repeat('a', 64),
            jsonb_build_object(
                'tailored_summary', 'Smoke-test summary',
                'tailored_bullets', jsonb_build_array('Smoke-test bullet'),
                'skill_gaps', jsonb_build_array()
            ),
            %s, %s
        )).id::text
        """,
        (
            f"job-{idempotency_key}",
            idempotency_key,
            idempotency_key,
            fingerprint,
            idempotency_key,
        ),
    )
    row = cursor.fetchone()
    if row is None:
        raise SmokeCheckError("prepare_application did not return an application.")
    return str(row[0])


def _fingerprint(idempotency_key: str) -> str:
    """Create the same deterministic 64-character value for one smoke proposal."""

    return ("f" + idempotency_key.removeprefix("smoke-"))[:64].ljust(64, "0")


def run_smoke_check(database_url: str) -> SmokeResult:
    """Run all checks in a rollback-only transaction against a local database."""

    _require_local_url(database_url)
    try:
        import psycopg
    except ImportError as error:  # pragma: no cover - depends on local environment
        raise SmokeCheckError("psycopg is required; install requirements.txt first.") from error

    user_a = str(uuid4())
    user_b = str(uuid4())
    key_a = f"smoke-{uuid4().hex}"
    key_b = f"smoke-{uuid4().hex}"

    try:
        connection = psycopg.connect(database_url)
    except psycopg.Error as error:
        raise SmokeCheckError(
            "Could not connect to the local PostgreSQL database; verify DATABASE_URL and credentials."
        ) from error

    with closing(connection):
        try:
            with connection.cursor() as cursor:
                _assert_schema(cursor)

                _set_user(cursor, user_a)
                application_a = _prepare(cursor, user_a, key_a)
                duplicate_a = _prepare(cursor, user_a, key_a)
                if duplicate_a != application_a:
                    raise SmokeCheckError("Idempotent prepare returned a different application.")

                prepared_count = _fetch_value(
                    cursor,
                    "SELECT count(*) FROM public.application_events WHERE application_id = %s::uuid",
                    (application_a,),
                )
                if prepared_count != 1:
                    raise SmokeCheckError(
                        f"Expected one prepared event after duplicate prepare; got {prepared_count}."
                    )

                cursor.execute(
                    "SELECT public.approve_application(%s::uuid)", (application_a,)
                )
                cursor.fetchone()
                cursor.execute(
                    "SELECT (public.send_application_dry_run(%s::uuid, %s)).status",
                    (application_a, _fingerprint(key_a)),
                )
                row = cursor.fetchone()
                if row is None:
                    raise SmokeCheckError("send_application_dry_run did not return an application.")
                status = row[0]
                if status != "sent":
                    raise SmokeCheckError(f"Expected dry-run send to reach sent; got {status}.")

                event_count = _fetch_value(
                    cursor,
                    "SELECT count(*) FROM public.application_events WHERE application_id = %s::uuid",
                    (application_a,),
                )
                if event_count != 3:
                    raise SmokeCheckError(f"Expected 3 lifecycle events; got {event_count}.")

                _set_user(cursor, user_b)
                application_b = _prepare(cursor, user_b, key_b)
                if application_b == application_a:
                    raise SmokeCheckError("Two users unexpectedly received the same application.")
                cursor.execute(
                    "SELECT (public.cancel_application(%s::uuid)).status", (application_b,)
                )
                row = cursor.fetchone()
                if row is None or row[0] != "cancelled":
                    raise SmokeCheckError("User B's cancellation did not reach cancelled.")
                user_b_event_count = _fetch_value(
                    cursor,
                    "SELECT count(*) FROM public.application_events WHERE application_id = %s::uuid",
                    (application_b,),
                )
                if user_b_event_count != 2:
                    raise SmokeCheckError(
                        f"Expected 2 events for user B's prepare/cancel flow; got {user_b_event_count}."
                    )
                try:
                    cursor.execute(
                        "SELECT public.approve_application(%s::uuid)", (application_a,)
                    )
                    cursor.fetchone()
                except psycopg.Error:
                    pass
                else:
                    raise SmokeCheckError("User B was able to transition user A's application.")
        finally:
            connection.rollback()

    return SmokeResult(application_a, int(event_count), application_b)


def main() -> int:
    """Run the smoke check, skipping cleanly when no database is configured."""

    database_url = _database_url()
    if database_url is None:
        print("SKIPPED: DATABASE_URL is not set; local PostgreSQL smoke checks were not run.")
        return 0
    try:
        result = run_smoke_check(database_url)
    except SmokeCheckError as error:
        print(f"FAILED: {error}", file=sys.stderr)
        return 1
    print(
        "PASSED: local PostgreSQL schema, pgvector, ownership, idempotency, "
        f"lifecycle, and event-count checks ({result.event_count} events)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
