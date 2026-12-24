"""Focused tests for local JWT verification and PostgreSQL ownership boundaries."""

from datetime import datetime, timezone
from hashlib import sha256
from typing import Any

import jwt
import pytest

from application.auth import AuthenticatedUser, AuthenticationError, LocalJWTTokenVerifier
from application.errors import ApplicationError
from application.proposals import prepare_proposal
from application.repository import PostgresApplicationRepository


USER = AuthenticatedUser(
    user_id="00000000-0000-0000-0000-000000000001",
    access_token="user-a-jwt",
    email="a@example.com",
    display_name="User A",
)
RESUME_SHA256 = "a" * 64


def _proposal():
    return prepare_proposal(
        {
            "id": "job-1",
            "source": "adzuna",
            "title": "Backend Engineer",
            "company": "Acme",
            "apply_email": "jobs@acme.example",
        },
        {
            "job_title": "Backend Engineer",
            "company": "Acme",
            "tailored_summary": "Python engineer building APIs.",
            "tailored_bullets": ["Built REST APIs with Python."],
            "skill_gaps": [],
        },
        f"managed://{USER.user_id}/{RESUME_SHA256}.pdf",
    )


def _row(proposal, *, user_id: str = USER.user_id, status: str = "ready_for_review") -> dict[str, object]:
    return {
        "id": proposal.proposal_id,
        "user_id": user_id,
        "idempotency_key": proposal.idempotency_key,
        "proposal_fingerprint": proposal.idempotency_key,
        "job_id": proposal.job_id,
        "source": proposal.source,
        "source_job_url": proposal.source_job_url,
        "job_title": proposal.job_title,
        "company": proposal.company,
        "recipient_email": proposal.recipient.email,
        "recipient_name": proposal.recipient.name,
        "recipient_source": "apply_email",
        "subject": proposal.subject,
        "body": proposal.body,
        "resume_ref": proposal.resume_path,
        "tailored_resume": proposal.tailored_resume.model_dump(mode="json"),
        "status": status,
        "created_at": proposal.created_at,
        "approved_at": datetime.now(timezone.utc),
    }


class FakeCursor:
    def __init__(self, rows: list[dict[str, object] | None]) -> None:
        self.rows = list(rows)
        self.executed: list[tuple[str, tuple[Any, ...]]] = []

    def execute(self, sql: str, params: tuple[Any, ...]) -> None:
        self.executed.append((" ".join(sql.split()), params))

    def fetchone(self) -> dict[str, object] | None:
        return self.rows.pop(0) if self.rows else None


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self.fake_cursor = cursor
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def cursor(self) -> FakeCursor:
        return self.fake_cursor

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed = True


def test_local_token_verifier_requires_signed_expiring_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "a-local-development-secret-that-is-long-enough")
    token = jwt.encode(
        {"sub": USER.user_id, "email": USER.email, "display_name": USER.display_name, "exp": 4102444800},
        "a-local-development-secret-that-is-long-enough",
        algorithm="HS256",
    )
    assert LocalJWTTokenVerifier().verify(token) == AuthenticatedUser(USER.user_id, token, USER.email, USER.display_name)

    with pytest.raises(AuthenticationError):
        LocalJWTTokenVerifier().verify(token + "tampered")


def test_local_token_verifier_rejects_missing_or_invalid_subject(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "a-local-development-secret-that-is-long-enough")
    for claims in ({"exp": 4102444800}, {"sub": "not-a-uuid", "exp": 4102444800}):
        token = jwt.encode(claims, "a-local-development-secret-that-is-long-enough", algorithm="HS256")
        with pytest.raises(AuthenticationError):
            LocalJWTTokenVerifier().verify(token)


def test_prepare_uses_verified_user_id_and_parameterized_sql() -> None:
    proposal = _proposal()
    saved_row = _row(proposal)
    cursor = FakeCursor([None, saved_row])
    connection = FakeConnection(cursor)
    repository = PostgresApplicationRepository(lambda: connection)

    saved = repository.prepare(USER, proposal, RESUME_SHA256)

    assert saved.proposal_id == proposal.proposal_id
    assert connection.commits == 1
    assert connection.closed
    assert any("INSERT INTO app_users" in sql for sql, _ in cursor.executed)
    insert_sql, insert_params = next(
        (sql, params) for sql, params in cursor.executed if "INSERT INTO applications" in sql
    )
    assert "INSERT INTO applications" in insert_sql
    assert USER.user_id in insert_params
    assert "user_id" in insert_sql
    assert "owner_user_id" not in insert_sql


def test_get_is_scoped_to_user_and_returns_safe_not_found() -> None:
    cursor = FakeCursor([None])
    connection = FakeConnection(cursor)
    repository = PostgresApplicationRepository(lambda: connection)

    with pytest.raises(ApplicationError) as error:
        repository.get(USER, "application-id")

    assert error.value.code == "not_found"
    assert "SQL" not in error.value.message
    assert USER.user_id in cursor.executed[-1][1]


def test_unmanaged_resume_is_rejected_before_opening_database() -> None:
    proposal = _proposal().model_copy(update={"resume_path": "resume.pdf"})
    repository = PostgresApplicationRepository(lambda: pytest.fail("database must not be called"))

    with pytest.raises(ApplicationError, match="managed resume"):
        repository.prepare(USER, proposal, "a" * 64)


def test_database_failure_is_redacted() -> None:
    def broken_connection() -> FakeConnection:
        raise RuntimeError("secret SQL, C:\\private\\resume.pdf")

    repository = PostgresApplicationRepository(broken_connection)
    with pytest.raises(ApplicationError) as error:
        repository.get(USER, "application-id")
    assert error.value.code == "persistence_error"
    assert "secret" not in error.value.message
    assert "private" not in error.value.message
