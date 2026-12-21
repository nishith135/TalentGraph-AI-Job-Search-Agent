"""Focused tests for the Supabase repository seam without network or schema access."""

from types import SimpleNamespace
from hashlib import sha256

import pytest

from application.auth import AuthenticatedUser, SupabaseTokenVerifier
from application.errors import ApplicationError
from application.proposals import prepare_proposal
from application.repository import SupabaseApplicationRepository


USER = AuthenticatedUser(
    user_id="00000000-0000-0000-0000-000000000001",
    access_token="user-a-jwt",
)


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
        "managed://resume-1.pdf",
    )


class FakePostgrest:
    def __init__(self) -> None:
        self.token = None

    def auth(self, token: str) -> None:
        self.token = token


class FakeQuery:
    def __init__(self, row: dict[str, object]) -> None:
        self.row = row

    def execute(self) -> SimpleNamespace:
        return SimpleNamespace(data=self.row)


class FakeClient:
    def __init__(self, row: dict[str, object]) -> None:
        self.postgrest = FakePostgrest()
        self.row = row
        self.rpc_args: dict[str, object] | None = None

    def rpc(self, name: str, args: dict[str, object]) -> FakeQuery:
        self.rpc_args = {"name": name, **args}
        return FakeQuery(self.row)


def _row(proposal) -> dict[str, object]:
    return {
        "id": proposal.proposal_id,
        "idempotency_key": proposal.idempotency_key,
        "job_id": proposal.job_id,
        "source": proposal.source,
        "source_job_url": proposal.source_job_url,
        "job_title": proposal.job_title,
        "company": proposal.company,
        "recipient_email": proposal.recipient.email,
        "recipient_name": proposal.recipient.name,
        "recipient_source": proposal.recipient.extraction_reason,
        "subject": proposal.subject,
        "body": proposal.body,
        "resume_ref": proposal.resume_path,
        "tailored_resume": proposal.tailored_resume.model_dump(mode="json"),
        "status": "ready_for_review",
        "created_at": proposal.created_at,
    }


def test_supabase_repository_binds_rls_to_verified_token() -> None:
    proposal = _proposal()
    client = FakeClient(_row(proposal))
    repository = SupabaseApplicationRepository(lambda: client)

    saved = repository.prepare(USER, proposal, sha256(proposal.resume_path.encode()).hexdigest())

    assert saved.proposal_id == proposal.proposal_id
    assert client.postgrest.token == USER.access_token
    assert client.rpc_args is not None
    assert client.rpc_args["name"] == "prepare_application"
    assert "p_user_id" not in client.rpc_args


def test_supabase_token_verifier_returns_only_verified_auth_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeAuth:
        def get_user(self, token: str) -> SimpleNamespace:
            assert token == "real-token"
            return SimpleNamespace(user=SimpleNamespace(id=USER.user_id))

    class FakeAuthClient:
        auth = FakeAuth()

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "public-anon-key")
    verified = SupabaseTokenVerifier(lambda url, key: FakeAuthClient()).verify("real-token")
    assert verified == AuthenticatedUser(USER.user_id, "real-token")


def test_supabase_repository_rejects_unmanaged_resume_before_database_call() -> None:
    proposal = _proposal().model_copy(update={"resume_path": "resume.pdf"})
    repository = SupabaseApplicationRepository(lambda: pytest.fail("database must not be called"))

    with pytest.raises(ApplicationError, match="managed resume"):
        repository.prepare(USER, proposal, "a" * 64)


def test_supabase_repository_redacts_backend_failures() -> None:
    class BrokenClient(FakeClient):
        def rpc(self, name: str, args: dict[str, object]) -> FakeQuery:
            raise RuntimeError("secret SQL, /private/resume.pdf")

    repository = SupabaseApplicationRepository(lambda: BrokenClient({}))

    with pytest.raises(ApplicationError) as error:
        repository.prepare(USER, _proposal(), "a" * 64)
    assert error.value.code == "persistence_error"
    assert "secret" not in error.value.message
    assert "/private" not in error.value.message
