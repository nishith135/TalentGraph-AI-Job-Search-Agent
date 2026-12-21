"""Strict transport models for the in-memory application API."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from application.models import (
    ApplicationApproval,
    ApplicationProposal,
    ApplicationStatus,
    DryRunMessage,
    Recipient,
    SendResult,
    TailoredResumeInput,
)


class _StrictApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PrepareApplicationRequest(_StrictApiModel):
    """Input needed to create a reviewable proposal from an existing match."""

    job: dict[str, Any]
    tailored_resume: TailoredResumeInput
    resume_path: str = Field(min_length=1, max_length=2048)
    resume_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class SendApplicationRequest(_StrictApiModel):
    """The only send option is an explicit dry-run request."""

    dry_run: bool = True


class ApplicationProposalResponse(_StrictApiModel):
    proposal_id: str
    idempotency_key: str
    job_id: str
    source: str
    source_job_url: str | None
    job_title: str
    company: str
    recipient: Recipient
    subject: str
    body: str
    resume_path: str
    tailored_resume: TailoredResumeInput
    status: ApplicationStatus
    created_at: datetime

    @classmethod
    def from_proposal(cls, proposal: ApplicationProposal) -> "ApplicationProposalResponse":
        return cls.model_validate(proposal.model_dump())


class ApplicationApprovalResponse(_StrictApiModel):
    proposal_id: str
    approved_at: datetime

    @classmethod
    def from_approval(cls, approval: ApplicationApproval) -> "ApplicationApprovalResponse":
        return cls.model_validate(approval.model_dump())


class DryRunMessageResponse(_StrictApiModel):
    to: str
    subject: str
    body: str
    resume_path: str

    @classmethod
    def from_message(cls, message: DryRunMessage) -> "DryRunMessageResponse":
        return cls.model_validate(message.model_dump())


class SendApplicationResponse(_StrictApiModel):
    proposal_id: str
    idempotency_key: str
    status: ApplicationStatus
    dry_run: bool
    rendered_message: DryRunMessageResponse
    sent_at: datetime

    @classmethod
    def from_result(cls, result: SendResult) -> "SendApplicationResponse":
        return cls.model_validate(result.model_dump())


class ApplicationErrorResponse(_StrictApiModel):
    code: str
    message: str
