"""In-memory proposal lifecycle and dry-run-only sending."""

from collections.abc import Mapping
from threading import RLock
from typing import Any

from application.errors import ApplicationError
from application.models import (
    ApplicationApproval,
    ApplicationProposal,
    ApplicationStatus,
    DryRunMessage,
    SendResult,
)
from application.proposals import prepare_proposal
from application.auth import AuthenticatedUser
from application.repository import ApplicationRepository, InMemoryApplicationRepository


class DryRunEmailSender:
    """Render an email locally; this class has no external transport."""

    def send(self, proposal: ApplicationProposal) -> SendResult:
        return SendResult(
            proposal_id=proposal.proposal_id,
            idempotency_key=proposal.idempotency_key,
            status=ApplicationStatus.SENT,
            dry_run=True,
            rendered_message=DryRunMessage(
                to=proposal.recipient.email,
                subject=proposal.subject,
                body=proposal.body,
                resume_path=proposal.resume_path,
            ),
        )


class InMemoryApplicationService:
    """Explicitly non-durable proposal lifecycle boundary."""

    def __init__(self) -> None:
        self._proposals: dict[str, ApplicationProposal] = {}
        self._sent_keys: set[str] = set()
        self._lock = RLock()
        # Deliberately owned by this boundary: no provider or injectable transport.
        self._sender = DryRunEmailSender()

    def prepare(
        self,
        job: Mapping[str, object],
        tailored_resume: Mapping[str, object],
        resume_path: str,
    ) -> ApplicationProposal:
        proposal = prepare_proposal(job, tailored_resume, resume_path)
        with self._lock:
            if proposal.idempotency_key in {item.idempotency_key for item in self._proposals.values()}:
                raise ApplicationError("duplicate_proposal", "An equivalent application proposal already exists.")
            self._proposals[proposal.proposal_id] = proposal
            return proposal

    def get(self, proposal_id: str) -> ApplicationProposal:
        proposal = self._proposals.get(proposal_id)
        if proposal is None:
            raise ApplicationError("not_found", "Application proposal was not found.")
        return proposal

    def approve(self, proposal_id: str) -> ApplicationApproval:
        with self._lock:
            proposal = self.get(proposal_id)
            if proposal.status is not ApplicationStatus.READY_FOR_REVIEW and proposal.status is not ApplicationStatus.FAILED:
                raise ApplicationError("invalid_transition", "This proposal cannot be approved in its current state.")
            updated = proposal.model_copy(update={"status": ApplicationStatus.APPROVED})
            self._proposals[proposal_id] = updated
            return ApplicationApproval(proposal_id=proposal_id)

    def cancel(self, proposal_id: str) -> ApplicationProposal:
        with self._lock:
            proposal = self.get(proposal_id)
            if proposal.status not in (ApplicationStatus.READY_FOR_REVIEW, ApplicationStatus.APPROVED, ApplicationStatus.FAILED):
                raise ApplicationError("invalid_transition", "This proposal cannot be cancelled in its current state.")
            updated = proposal.model_copy(update={"status": ApplicationStatus.CANCELLED})
            self._proposals[proposal_id] = updated
            return updated

    def send(self, proposal_id: str, *, dry_run: bool = True) -> SendResult:
        if dry_run is not True:
            raise ApplicationError("real_delivery_disabled", "External email delivery is disabled for this workflow.")
        with self._lock:
            proposal = self.get(proposal_id)
            if proposal.idempotency_key in self._sent_keys or proposal.status is ApplicationStatus.SENT:
                raise ApplicationError("duplicate_send", "This application has already been sent.")
            if proposal.status is not ApplicationStatus.APPROVED:
                raise ApplicationError("approval_required", "The exact proposal must be approved before sending.")
            try:
                result = self._sender.send(proposal)
            except Exception:
                self._proposals[proposal_id] = proposal.model_copy(update={"status": ApplicationStatus.FAILED})
                raise ApplicationError("send_failed", "The dry-run message could not be rendered.") from None
            self._sent_keys.add(proposal.idempotency_key)
            self._proposals[proposal_id] = proposal.model_copy(update={"status": ApplicationStatus.SENT})
            return result


class ApplicationService:
    """Application workflow that derives every write scope from the verified user."""

    def __init__(self, repository: ApplicationRepository | None = None) -> None:
        self._repository = repository or InMemoryApplicationRepository()

    def prepare(
        self,
        user: AuthenticatedUser,
        job: Mapping[str, object],
        tailored_resume: Mapping[str, object],
        resume_path: str,
        resume_sha256: str,
    ) -> ApplicationProposal:
        return self._repository.prepare(
            user,
            prepare_proposal(job, tailored_resume, resume_path),
            resume_sha256,
        )

    def get(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        return self._repository.get(user, proposal_id)

    def approve(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationApproval:
        return self._repository.approve(user, proposal_id)

    def cancel(self, user: AuthenticatedUser, proposal_id: str) -> ApplicationProposal:
        return self._repository.cancel(user, proposal_id)

    def send(self, user: AuthenticatedUser, proposal_id: str, *, dry_run: bool = True) -> SendResult:
        if dry_run is not True:
            raise ApplicationError("real_delivery_disabled", "External email delivery is disabled for this workflow.")
        result: Any = self._repository.send(user, proposal_id)
        proposal = result["proposal"] if isinstance(result, dict) and "proposal" in result else None
        if proposal is None:
            proposal = self._repository.get(user, proposal_id)
        return DryRunEmailSender().send(proposal)
