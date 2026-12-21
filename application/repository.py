"""Ownership-aware persistence boundary for application proposals."""

from collections.abc import Mapping
import os
import re
from threading import RLock
from typing import Any, Protocol
from uuid import UUID

from dotenv import load_dotenv
from supabase import create_client
from application.auth import AuthenticatedUser
from application.errors import ApplicationError
from application.models import ApplicationApproval, ApplicationProposal, ApplicationStatus
from application.proposals import prepare_proposal


class ApplicationRepository(Protocol):
    def prepare(self, user: AuthenticatedUser, proposal: ApplicationProposal, resume_sha256: str) -> ApplicationProposal: ...
    def get(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal: ...
    def approve(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationApproval: ...
    def cancel(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal: ...
    def send(self, user: AuthenticatedUser, proposal_id: str) -> dict[str, Any]: ...


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, AttributeError):
        raise ApplicationError("invalid_user", "The authenticated user is invalid.") from None


def default_supabase_client() -> Any:
    load_dotenv()
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise ApplicationError("persistence_error", "Application persistence is unavailable.")
    return create_client(url, key)


def _single(data: Any) -> Mapping[str, Any] | None:
    if isinstance(data, list):
        return data[0] if data and isinstance(data[0], Mapping) else None
    return data if isinstance(data, Mapping) else None


def proposal_from_row(row: Mapping[str, Any]) -> ApplicationProposal:
    """Convert only server-returned fields into the existing validated model."""
    try:
        recipient = {
            "email": row["recipient_email"],
            "name": row.get("recipient_name"),
            "source_job_url": row.get("source_job_url"),
            "extraction_reason": row.get("recipient_source", "persisted recipient"),
        }
        return ApplicationProposal(
            proposal_id=str(row["id"]),
            idempotency_key=str(row["idempotency_key"]),
            job_id=str(row["job_id"]),
            source=str(row["source"]),
            source_job_url=row.get("source_job_url"),
            job_title=str(row["job_title"]),
            company=str(row["company"]),
            recipient=recipient,
            subject=str(row["subject"]),
            body=str(row["body"]),
            resume_path=str(row["resume_ref"]),
            tailored_resume=row["tailored_resume"],
            status=ApplicationStatus(str(row.get("status", ApplicationStatus.READY_FOR_REVIEW))),
            created_at=row["created_at"],
        )
    except (KeyError, TypeError, ValueError):
        raise ApplicationError("persistence_error", "The persisted application data is invalid.") from None


class SupabaseApplicationRepository:
    """Use the caller's JWT for RLS and RPCs for lifecycle mutations."""

    def __init__(self, client_factory: Any = default_supabase_client) -> None:
        self._client_factory = client_factory

    def _client(self, user: AuthenticatedUser) -> Any:
        client = self._client_factory()
        postgrest = getattr(client, "postgrest", None)
        if postgrest is None or not hasattr(postgrest, "auth"):
            raise ApplicationError("persistence_error", "Application persistence is unavailable.")
        postgrest.auth(user.access_token)
        return client

    @staticmethod
    def _result(response: Any) -> Mapping[str, Any] | None:
        return _single(getattr(response, "data", response))

    def prepare(self, user: AuthenticatedUser, proposal: ApplicationProposal, resume_sha256: str) -> ApplicationProposal:
        _uuid(user.user_id)
        if not proposal.resume_path.startswith("managed://"):
            raise ApplicationError("managed_resume_required", "A managed resume reference is required.")
        if not isinstance(resume_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", resume_sha256):
            raise ApplicationError("invalid_proposal", "A valid resume fingerprint is required.")
        client = self._client(user)
        try:
            recipient_source = proposal.recipient.extraction_reason
            if recipient_source.startswith("explicit job field: "):
                recipient_source = recipient_source.removeprefix("explicit job field: ")
            elif recipient_source == "clearly labelled email text":
                recipient_source = "description_label"
            response = client.rpc(
                "prepare_application",
                {
                    "p_job_id": proposal.job_id,
                    "p_source": proposal.source,
                    "p_source_job_url": proposal.source_job_url,
                    "p_job_title": proposal.job_title,
                    "p_company": proposal.company,
                    "p_recipient_email": proposal.recipient.email,
                    "p_recipient_name": proposal.recipient.name,
                    "p_recipient_source": recipient_source,
                    "p_subject": proposal.subject,
                    "p_body": proposal.body,
                    "p_resume_ref": proposal.resume_path,
                    "p_resume_sha256": resume_sha256,
                    "p_tailored_resume": proposal.tailored_resume.model_dump(mode="json"),
                    "p_proposal_fingerprint": proposal.idempotency_key,
                    "p_idempotency_key": proposal.idempotency_key,
                },
            ).execute()
            row = self._result(response)
        except Exception as error:
            raise ApplicationError("persistence_error", "The application could not be saved.") from error
        if row is None:
            raise ApplicationError("persistence_error", "The application could not be saved.")
        return proposal_from_row(row)

    def get(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        _uuid(user.user_id)
        client = self._client(user)
        try:
            response = client.table("applications").select("*").eq("id", proposal_id).maybe_single().execute()
            row = self._result(response)
        except Exception as error:
            raise ApplicationError("persistence_error", "The application could not be loaded.") from error
        if row is None:
            raise ApplicationError("not_found", "Application proposal was not found.")
        return proposal_from_row(row)

    def _transition(
        self,
        user: AuthenticatedUser,
        function: str,
        proposal_id: str,
        *,
        expected_fingerprint: str | None = None,
    ) -> Mapping[str, Any]:
        _uuid(user.user_id)
        client = self._client(user)
        args: dict[str, Any] = {"p_application_id": proposal_id}
        if expected_fingerprint is not None:
            args["p_expected_proposal_fingerprint"] = expected_fingerprint
        try:
            row = self._result(client.rpc(function, args).execute())
        except Exception as error:
            raise ApplicationError("transition_failed", "The application transition could not be completed.") from error
        if row is None:
            raise ApplicationError("not_found", "Application proposal was not found.")
        return row

    def approve(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationApproval:
        row = self._transition(user, "approve_application", proposal_id)
        return ApplicationApproval(proposal_id=str(row.get("id", proposal_id)), approved_at=row["approved_at"])

    def cancel(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        return proposal_from_row(self._transition(user, "cancel_application", proposal_id))

    def send(self, user: AuthenticatedUser, proposal_id: str) -> dict[str, Any]:
        proposal = self.get(user, proposal_id)
        return dict(
            self._transition(
                user,
                "send_application_dry_run",
                proposal_id,
                expected_fingerprint=proposal.idempotency_key,
            )
        )


class InMemoryApplicationRepository:
    """Offline fake with the same ownership and idempotency rules as persistence."""

    def __init__(self) -> None:
        self._proposals: dict[str, tuple[str, ApplicationProposal]] = {}
        self._lock = RLock()

    def prepare(self, user: AuthenticatedUser, proposal: ApplicationProposal, resume_sha256: str) -> ApplicationProposal:
        with self._lock:
            existing = next((item for owner, item in self._proposals.values() if owner == user.user_id and item.idempotency_key == proposal.idempotency_key), None)
            if existing is not None:
                return existing
            self._proposals[proposal.proposal_id] = (user.user_id, proposal)
            return proposal

    def _owned(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        record = self._proposals.get(proposal_id)
        if record is None or record[0] != user.user_id:
            raise ApplicationError("not_found", "Application proposal was not found.")
        return record[1]

    def get(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        return self._owned(user, proposal_id)

    def approve(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationApproval:
        with self._lock:
            proposal = self._owned(user, proposal_id)
            if proposal.status not in (ApplicationStatus.READY_FOR_REVIEW, ApplicationStatus.FAILED):
                raise ApplicationError("invalid_transition", "This proposal cannot be approved in its current state.")
            self._proposals[proposal_id] = (user.user_id, proposal.model_copy(update={"status": ApplicationStatus.APPROVED}))
            return ApplicationApproval(proposal_id=proposal_id)

    def cancel(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        with self._lock:
            proposal = self._owned(user, proposal_id)
            if proposal.status not in (ApplicationStatus.READY_FOR_REVIEW, ApplicationStatus.APPROVED, ApplicationStatus.FAILED):
                raise ApplicationError("invalid_transition", "This proposal cannot be cancelled in its current state.")
            updated = proposal.model_copy(update={"status": ApplicationStatus.CANCELLED})
            self._proposals[proposal_id] = (user.user_id, updated)
            return updated

    def send(self, user: AuthenticatedUser, proposal_id: str) -> dict[str, Any]:
        with self._lock:
            proposal = self._owned(user, proposal_id)
            if proposal.status is ApplicationStatus.SENT:
                raise ApplicationError("duplicate_send", "This application has already been sent.")
            if proposal.status is not ApplicationStatus.APPROVED:
                raise ApplicationError("approval_required", "The exact proposal must be approved before sending.")
            updated = proposal.model_copy(update={"status": ApplicationStatus.SENT})
            self._proposals[proposal_id] = (user.user_id, updated)
            return {"proposal": updated, "dry_run": True}
